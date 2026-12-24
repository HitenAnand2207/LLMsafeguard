"""Forwards sanitized chat requests to Groq's OpenAI-compatible API."""

from typing import AsyncIterator

import httpx

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
_TIMEOUT = httpx.Timeout(60.0, connect=10.0)


class ProviderError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _explain(response: httpx.Response) -> ProviderError:
    status = response.status_code
    if status in (401, 403):
        return ProviderError(502, "Groq rejected the API key. Check the Groq key in Settings.")
    try:
        detail = str(response.json()["error"]["message"])[:400]
    except (ValueError, KeyError, TypeError):
        detail = f"Groq returned status {status}."
    # Caller mistakes keep their status so client libraries react correctly.
    return ProviderError(status if status in (400, 404, 413, 422, 429) else 502, f"Groq: {detail}")


async def _open(client: httpx.AsyncClient, payload: dict, api_key: str) -> httpx.Response:
    request = client.build_request(
        "POST", GROQ_API_URL, json=payload, headers={"Authorization": f"Bearer {api_key}"}
    )
    try:
        response = await client.send(request, stream=True)
        if response.is_error:
            await response.aread()
            raise _explain(response)
        return response
    except httpx.TimeoutException as exc:
        raise ProviderError(504, "Groq took too long to answer. Try again.") from exc
    except httpx.RequestError as exc:
        raise ProviderError(502, "Could not reach Groq. Try again shortly.") from exc


async def call_groq(payload: dict, api_key: str) -> dict:
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        response = await _open(client, payload, api_key)
        try:
            await response.aread()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(502, "Groq's answer was cut off. Try again.") from exc


async def stream_groq(payload: dict, api_key: str) -> AsyncIterator[bytes]:
    """Connects first, so errors surface as a normal HTTP status and not mid-stream."""
    client = httpx.AsyncClient(timeout=_TIMEOUT)
    try:
        response = await _open(client, payload, api_key)
    except BaseException:
        await client.aclose()
        raise

    async def body():
        try:
            async for chunk in response.aiter_bytes():
                yield chunk
        finally:
            await response.aclose()
            await client.aclose()

    return body()
