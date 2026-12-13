from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import Perm, decode_access_token, has_permission
from app.database.mongo import get_db

bearer = HTTPBearer(auto_error=False)
UNAUTHORISED = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated",
                             headers={"WWW-Authenticate": "Bearer"})


def db_dep():
    return get_db()


DB = Annotated[object, Depends(db_dep)]


async def current_user(db: DB, creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    if creds is None or creds.scheme.lower() != "bearer":
        raise UNAUTHORISED
    try:
        payload = decode_access_token(creds.credentials)
    except jwt.PyJWTError:
        raise UNAUTHORISED from None
    user = await db.users.find_one({"email": payload["sub"]})
    # token_version lets us revoke sessions on role change, deactivation or password change.
    if not user or not user.get("is_active", True) or user.get("token_version", 0) != payload.get("tv"):
        raise UNAUTHORISED
    return user


CurrentUser = Annotated[dict, Depends(current_user)]


def require(*perms: Perm):
    async def checker(user: CurrentUser) -> dict:
        missing = [p for p in perms if not has_permission(user["role"], p)]
        if missing:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission for this action")
        return user
    return checker


def pagination(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200)) -> tuple[int, int]:
    return page, page_size


Pagination = Annotated[tuple[int, int], Depends(pagination)]
