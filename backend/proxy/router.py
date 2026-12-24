"""Guard endpoints: scan a prompt, or scan and forward it to the model."""

import json
from typing import Any, List, Literal, Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

import config
import security
from db import User
from detectors.engine import ScanResult, redact, scan, should_block_injection
from providers.groq_provider import ProviderError, call_groq, stream_groq
from proxy import logs
from security import api_caller, current_user, limiter

router = APIRouter()

MAX_CHARS = 20_000
MAX_TOTAL_CHARS = 200_000
FORWARDED_OPTIONS = {
    "temperature", "top_p", "stop", "seed", "n", "stream", "stream_options",
    "max_tokens", "max_completion_tokens", "presence_penalty", "frequency_penalty",
    "response_format", "reasoning_effort", "reasoning_format",
    "tools", "tool_choice", "parallel_tool_calls",
}  # fmt: skip


class TextPart(BaseModel):
    type: Literal["text"]
    text: str = Field(max_length=MAX_CHARS)


class Message(BaseModel):
    role: Literal["system", "developer", "user", "assistant", "tool"]
    content: Union[str, List[TextPart], None] = None
    name: Optional[str] = Field(default=None, max_length=64)
    tool_calls: Optional[List[dict]] = None
    tool_call_id: Optional[str] = Field(default=None, max_length=128)

    @field_validator("content")
    @classmethod
    def check_content(cls, value):
        if isinstance(value, str) and len(value) > MAX_CHARS:
            raise ValueError(f"a message can hold at most {MAX_CHARS} characters")
        return value


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="allow")
    model: Optional[str] = Field(default=None, max_length=128)
    messages: List[Message] = Field(min_length=1, max_length=500)
    stream: bool = False
    block_on_injection: Optional[bool] = None  # None: follow the account's policy
    block_on_confidential: Optional[bool] = None


class Prompt(BaseModel):
    prompt: str = Field(min_length=1, max_length=MAX_CHARS)

    @field_validator("prompt")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Write something to scan first.")
        return value


class DemoPrompt(Prompt):
    prompt: str = Field(min_length=1, max_length=2000)


def _redact_json(value: Any, found: list) -> Any:
    """Redact inside parsed JSON so tool arguments stay valid JSON."""
    if isinstance(value, dict):
        return {k: _redact_json(v, found) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_json(v, found) for v in value]
    if isinstance(value, bool) or value is None:
        return value
    text = value if isinstance(value, str) else json.dumps(value)
    clean, spans = redact(text)
    found.extend(spans)
    return clean if spans else value


def _summarise(spans: list, injections: list[dict], confidential: list[dict]) -> list[dict]:
    """One entry per kind and type, without the sensitive text itself."""
    found = [{"kind": "redaction", "type": s.rule["type"], "severity": s.rule["severity"]} for s in spans]
    found += [
        {"kind": "injection", "type": f["category"], "severity": f["severity"], "description": f["description"]}
        for i in injections
        for f in i["findings"]
    ]
    found += [{"kind": "confidential", **f} for f in confidential]
    return list({(f["kind"], f["type"]): f for f in found}.values())


def _outcome(findings: list[dict], blocked: bool) -> str:
    kinds = {f["kind"] for f in findings}
    if blocked:
        return "blocked"
    if kinds & {"injection", "confidential"}:
        return "flagged"
    return "redacted" if kinds else "passed"


@router.post("/v1/chat/completions", tags=["guard"])
async def chat_completions(request: ChatRequest, user: User = Depends(api_caller)):
    """OpenAI-compatible. Redacts every message, then forwards to Groq unless blocked."""
    model = request.model or config.DEFAULT_MODEL
    total = sum(len(m.content) if isinstance(m.content, str) else sum(len(p.text) for p in m.content or [])
                for m in request.messages)  # fmt: skip
    if total > MAX_TOTAL_CHARS:
        raise HTTPException(413, f"The conversation is over {MAX_TOTAL_CHARS} characters.")

    def scan_messages():
        spans, injections, confidential, shown, outgoing = [], [], [], "", []
        for message in request.messages:
            clean = message.model_dump(exclude_none=True)
            parts = [message.content] if isinstance(message.content, str) else [p.text for p in message.content or []]
            cleaned = []
            for part in parts:
                result = scan(part)
                cleaned.append(result.sanitized)
                spans.extend(result.spans)
                # System and assistant text comes from the app itself. User text and
                # tool results (web pages, files) are where attacks arrive.
                if message.role in {"user", "tool"}:
                    injections.append(result.injection)
                    confidential.extend(result.confidential)
            if isinstance(message.content, str):
                clean["content"] = cleaned[0]
            elif message.content is not None:
                clean["content"] = [{"type": "text", "text": t} for t in cleaned]
            elif message.role == "assistant":
                clean["content"] = None
            for call in clean.get("tool_calls", []):
                function = call.get("function")
                if isinstance(function, dict) and isinstance(function.get("arguments"), str):
                    try:
                        function["arguments"] = json.dumps(_redact_json(json.loads(function["arguments"]), spans))
                    except ValueError:
                        function["arguments"], extra = redact(function["arguments"])
                        spans.extend(extra)
            if message.role == "user":
                shown = "\n".join(cleaned)
            outgoing.append(clean)
        return spans, injections, confidential, shown, outgoing

    spans, injections, confidential, shown, outgoing = await run_in_threadpool(scan_messages)

    block_injection = True if request.block_on_injection is None else request.block_on_injection
    block_confidential = (
        user.block_confidential if request.block_on_confidential is None else request.block_on_confidential
    )
    injected = block_injection and any(should_block_injection(i, user.block_level) for i in injections)
    blocked = injected or (block_confidential and bool(confidential))
    findings = _summarise(spans, injections, confidential)
    event = {
        "source": "api",
        "model": model,
        "outcome": _outcome(findings, blocked),
        "text": shown,
        "findings": findings,
    }

    if blocked:
        event_id = await run_in_threadpool(logs.record, user.id, status="blocked", **event)
        kind = "injection" if injected else "confidential"
        return JSONResponse(
            status_code=403,
            content={
                "error": "Request blocked by Sovereign-LLM-Guard",
                "reason": "Prompt injection attempt detected"
                if injected
                else "Confidential or proprietary content detected",
                "details": ". ".join(f["description"] for f in findings if f["kind"] == kind),
                "request_id": event_id,
            },
        )

    api_key = security.decrypt(user.groq_key_encrypted) if user.groq_key_encrypted else None
    if not api_key:
        if not config.SHARED_GROQ_API_KEY:
            raise HTTPException(400, "No Groq key saved. Add yours in Settings, then try again.")
        if not await run_in_threadpool(logs.take_shared_key_slot, user.id):
            raise HTTPException(
                429, "You have used today's shared allowance. Add your own Groq key in Settings to continue."
            )
        api_key = config.SHARED_GROQ_API_KEY

    options = request.model_dump(exclude_none=True)
    payload = {k: v for k, v in options.items() if k in FORWARDED_OPTIONS}
    payload.update(model=model, messages=outgoing)

    event_id = await run_in_threadpool(logs.record, user.id, status="pending", **event)
    try:
        if request.stream:
            answer = StreamingResponse(await stream_groq(payload, api_key), media_type="text/event-stream")
        else:
            answer = await call_groq(payload, api_key)
    except ProviderError as exc:
        await run_in_threadpool(logs.set_status, event_id, "error", exc.message)
        raise HTTPException(exc.status, exc.message)
    await run_in_threadpool(logs.set_status, event_id, "success")
    return answer


def _scan_response(result: ScanResult, findings: list[dict], outcome: str) -> dict:
    return {
        "outcome": outcome,
        "original": result.original,
        "sanitized": result.sanitized,
        "findings": findings,
        "pii_detected": bool(result.spans),
        "injection_detected": result.injection["detected"],
        "confidential_detected": bool(result.confidential),
        "safe_to_send": outcome != "blocked",
    }


def _inspect(prompt: str, block_level: str, block_confidential: bool) -> dict:
    result = scan(prompt)
    findings = _summarise(result.spans, [result.injection], result.confidential)
    blocked = should_block_injection(result.injection, block_level) or (
        block_confidential and bool(result.confidential)
    )
    return _scan_response(result, findings, _outcome(findings, blocked))


@router.post("/guard/inspect", tags=["guard"])
def inspect_only(body: Prompt, user: User = Depends(api_caller)):
    """Scan a prompt with the account's policy, without sending it to a model."""
    response = _inspect(body.prompt, user.block_level, user.block_confidential)
    response["request_id"] = logs.record(
        user.id,
        source="test",
        status="inspect",
        outcome=response["outcome"],
        text=response["sanitized"],
        findings=response["findings"],
    )
    return response


@router.post("/api/demo/scan", tags=["guard"])
def demo_scan(body: DemoPrompt, request: Request):
    """The try-it box on the home page. Nothing is stored."""
    limiter.check(f"demo:{security.client_ip(request)}", 60, 60)
    return _inspect(body.prompt, "balanced", False)


# ─── Dashboard data ───────────────────────────────────────────────────────────


@router.get("/api/requests", tags=["dashboard"])
def list_requests(
    user: User = Depends(current_user),
    limit: int = Query(50, ge=1, le=100),
    before: Optional[int] = None,
    outcome: Optional[Literal["passed", "redacted", "flagged", "blocked"]] = None,
    q: str = Query("", max_length=200),
):
    return logs.list_events(user.id, limit=limit, before=before, outcome=outcome, query=q)


@router.delete("/api/requests", tags=["dashboard"])
def clear_requests(user: User = Depends(current_user)):
    return {"deleted": logs.clear(user.id)}


@router.get("/api/stats", tags=["dashboard"])
def get_stats(
    user: User = Depends(current_user),
    days: int = Query(14, ge=1, le=90),
    utc_offset: int = Query(0, ge=-840, le=840),
):
    return logs.stats(user.id, days=days, utc_offset_minutes=utc_offset)
