"""Audit trail of security-relevant and data-access actions."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import Request

from app.utils.mongo import utcnow

log = logging.getLogger("audit")


async def record(db, *, actor: str | None, action: str, resource: str | None = None,
                 resource_id: str | None = None, outcome: str = "success",
                 details: dict[str, Any] | None = None, request: Request | None = None) -> None:
    entry = {
        "at": utcnow(),
        "actor": actor or "anonymous",
        "action": action,
        "resource": resource,
        "resource_id": resource_id,
        "outcome": outcome,
        "details": details or {},
        "ip": request.client.host if request and request.client else None,
    }
    try:
        await db.audit_logs.insert_one(entry)
    except Exception:  # auditing must never break the request, but it must be visible
        log.exception("failed to write audit entry: %s", {k: entry[k] for k in ("actor", "action")})
