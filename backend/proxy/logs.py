"""Request history. Only redacted text is ever written here."""

import time
from collections import Counter
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

import config
from db import RequestEvent, SharedKeyUsage, db_session

MAX_TEXT = 4000


def record(user_id: str, **fields) -> int:
    fields["text"] = fields["text"][:MAX_TEXT]
    with db_session() as db:
        event = RequestEvent(user_id=user_id, **fields)
        db.add(event)
        db.flush()
        oldest_dropped = db.scalar(
            select(RequestEvent.id)
            .where(RequestEvent.user_id == user_id)
            .order_by(RequestEvent.id.desc())
            .offset(config.HISTORY_LIMIT)
            .limit(1)
        )
        if oldest_dropped is not None:
            db.execute(
                delete(RequestEvent).where(
                    RequestEvent.user_id == user_id, RequestEvent.id <= oldest_dropped
                )
            )
        return event.id


def set_status(event_id: int, status: str, error: str = "") -> None:
    """Updates by id, so parallel requests cannot overwrite each other's result."""
    with db_session() as db:
        event = db.get(RequestEvent, event_id)
        if event:
            event.status = status
            event.error = error[:500]


def list_events(user_id: str, *, limit: int, before: int | None, outcome: str | None, query: str) -> dict:
    statement = select(RequestEvent).where(RequestEvent.user_id == user_id)
    if before:
        statement = statement.where(RequestEvent.id < before)
    if outcome:
        statement = statement.where(RequestEvent.outcome == outcome)
    if query.strip():
        statement = statement.where(RequestEvent.text.icontains(query.strip(), autoescape=True))
    with db_session() as db:
        rows = db.scalars(statement.order_by(RequestEvent.id.desc()).limit(limit + 1)).all()
    return {
        "requests": [
            {
                column: getattr(row, column)
                for column in ("id", "created_at", "source", "model", "outcome", "status", "text", "findings", "error")
            }
            for row in rows[:limit]
        ],
        "has_more": len(rows) > limit,
    }


def clear(user_id: str) -> int:
    with db_session() as db:
        return db.execute(delete(RequestEvent).where(RequestEvent.user_id == user_id)).rowcount


def stats(user_id: str, *, days: int, utc_offset_minutes: int) -> dict:
    """Outcome counts per local day, plus how often each kind of finding came up."""
    zone = timezone(timedelta(minutes=utc_offset_minutes))
    today = datetime.now(zone).date()
    dates = [today - timedelta(days=n) for n in reversed(range(days))]
    since = datetime(dates[0].year, dates[0].month, dates[0].day, tzinfo=zone).timestamp()
    daily = {d.isoformat(): Counter() for d in dates}
    totals, types = Counter(), Counter()
    with db_session() as db:
        rows = db.execute(
            select(RequestEvent.created_at, RequestEvent.outcome, RequestEvent.findings).where(
                RequestEvent.user_id == user_id, RequestEvent.created_at >= since
            )
        ).all()
    for created_at, outcome, findings in rows:
        totals[outcome] += 1
        day = datetime.fromtimestamp(created_at, zone).date().isoformat()
        if day in daily:
            daily[day][outcome] += 1
        types.update((f["kind"], f["type"]) for f in findings)
    names = ("passed", "redacted", "flagged", "blocked")
    return {
        "total": sum(totals.values()),
        "outcomes": {name: totals[name] for name in names},
        "days": [{"date": d, **{name: c[name] for name in names}} for d, c in daily.items()],
        "findings": [{"kind": k, "type": t, "requests": n} for (k, t), n in types.most_common(12)],
    }


def take_shared_key_slot(user_id: str) -> bool:
    """Counts one use of the shared Groq key. False once today's allowance is gone."""
    day = time.strftime("%Y-%m-%d", time.gmtime())
    with db_session() as db:
        usage = db.get(SharedKeyUsage, (user_id, day), with_for_update=True)
        if usage is None:
            usage = SharedKeyUsage(user_id=user_id, day=day, count=0)
            db.add(usage)
        if usage.count >= config.SHARED_KEY_DAILY_LIMIT:
            return False
        usage.count += 1
        return True
