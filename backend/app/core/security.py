"""Password hashing, JWT handling and the role -> permission matrix."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import StrEnum

import bcrypt
import jwt

from app.core.config import get_settings


# ---- Passwords ---------------------------------------------------------------
def hash_password(password: str) -> str:
    # bcrypt only uses the first 72 bytes; reject longer input instead of silently truncating.
    raw = password.encode("utf-8")
    if len(raw) > 72:
        raise ValueError("Password must be at most 72 bytes")
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(password: str, hashed: str) -> bool:
    raw = password.encode("utf-8")
    if len(raw) > 72:
        return False
    try:
        return bcrypt.checkpw(raw, hashed.encode("ascii"))
    except ValueError:
        return False


# A real hash of a random string, used to equalise timing when the user does not exist.
DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


# ---- Tokens ------------------------------------------------------------------
def create_access_token(subject: str, role: str, token_version: int) -> tuple[str, int]:
    s = get_settings()
    expires = timedelta(minutes=s.access_token_minutes)
    now = datetime.now(timezone.utc)
    payload = {"sub": subject, "role": role, "tv": token_version,
               "iat": now, "exp": now + expires, "type": "access"}
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm), int(expires.total_seconds())


def decode_access_token(token: str) -> dict:
    s = get_settings()
    payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm],
                         options={"require": ["sub", "exp", "iat"]})
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("wrong token type")
    return payload


# ---- Roles & permissions -----------------------------------------------------
class Role(StrEnum):
    ADMIN = "admin"
    COUNSELLOR = "counsellor"
    FACULTY = "faculty"
    VIEWER = "viewer"


class Perm(StrEnum):
    STUDENTS_READ = "students:read"           # individual student records
    STUDENTS_WRITE = "students:write"
    PREDICTIONS_RUN = "predictions:run"
    PREDICTIONS_READ = "predictions:read"
    FOLLOWUPS_READ = "followups:read"
    FOLLOWUPS_WRITE = "followups:write"
    ANALYTICS_READ = "analytics:read"         # aggregated, no individual records
    REPORTS_EXPORT = "reports:export"
    MODELS_READ = "models:read"
    MODELS_MANAGE = "models:manage"           # retrain / activate
    SETTINGS_MANAGE = "settings:manage"       # risk thresholds
    USERS_MANAGE = "users:manage"
    AUDIT_READ = "audit:read"


ROLE_PERMISSIONS: dict[Role, frozenset[Perm]] = {
    Role.ADMIN: frozenset(Perm),
    Role.COUNSELLOR: frozenset({
        Perm.STUDENTS_READ, Perm.PREDICTIONS_RUN, Perm.PREDICTIONS_READ, Perm.FOLLOWUPS_READ,
        Perm.FOLLOWUPS_WRITE, Perm.ANALYTICS_READ, Perm.REPORTS_EXPORT, Perm.MODELS_READ,
    }),
    Role.FACULTY: frozenset({
        Perm.STUDENTS_READ, Perm.PREDICTIONS_READ, Perm.FOLLOWUPS_READ, Perm.FOLLOWUPS_WRITE,
        Perm.ANALYTICS_READ, Perm.MODELS_READ,
    }),
    # Leadership view: aggregates only, never individual students.
    Role.VIEWER: frozenset({Perm.ANALYTICS_READ, Perm.REPORTS_EXPORT, Perm.MODELS_READ}),
}

ROLE_DESCRIPTIONS: dict[Role, str] = {
    Role.ADMIN: "Manages users, risk thresholds, models and student records; reads the audit log.",
    Role.COUNSELLOR: "Runs risk assessments and manages follow-ups for individual students.",
    Role.FACULTY: "Views student risk and records follow-up notes.",
    Role.VIEWER: "Sees aggregated analytics and reports only; no individual student data.",
}


def has_permission(role: str, perm: Perm) -> bool:
    try:
        return perm in ROLE_PERMISSIONS[Role(role)]
    except ValueError:
        return False
