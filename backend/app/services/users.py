from __future__ import annotations

from datetime import timedelta

from fastapi import HTTPException, status
from pymongo.errors import DuplicateKeyError

from app.core.config import get_settings
from app.core.security import DUMMY_HASH, ROLE_PERMISSIONS, Role, hash_password, verify_password
from app.schemas.auth import UserCreate, UserOut, UserUpdate
from app.utils.mongo import as_utc, oid, utcnow


def user_out(doc: dict) -> UserOut:
    return UserOut(
        id=str(doc["_id"]), email=doc["email"], full_name=doc["full_name"], role=doc["role"],
        is_active=doc.get("is_active", True),
        permissions=sorted(p.value for p in ROLE_PERMISSIONS[Role(doc["role"])]),
        created_at=as_utc(doc["created_at"]), last_login_at=as_utc(doc.get("last_login_at")),
    )


async def create_user(db, data: UserCreate) -> dict:
    now = utcnow()
    doc = {"email": data.email.lower(), "full_name": data.full_name, "role": data.role.value,
           "password_hash": hash_password(data.password), "is_active": True, "token_version": 0,
           "failed_logins": 0, "locked_until": None, "created_at": now, "updated_at": now}
    try:
        res = await db.users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with this email already exists") from None
    doc["_id"] = res.inserted_id
    return doc


async def authenticate(db, email: str, password: str) -> dict | None:
    """Returns the user or None. Locks the account after repeated failures."""
    s = get_settings()
    user = await db.users.find_one({"email": email.lower()})
    if user is None:
        verify_password(password, DUMMY_HASH)  # equalise timing
        return None
    now = utcnow()
    locked_until = as_utc(user.get("locked_until"))
    if locked_until and locked_until > now:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Too many failed attempts. Try again later.")
    if not verify_password(password, user["password_hash"]) or not user.get("is_active", True):
        failed = user.get("failed_logins", 0) + 1
        update = {"failed_logins": failed}
        if failed >= s.login_max_attempts:
            update = {"failed_logins": 0, "locked_until": now + timedelta(minutes=s.login_lockout_minutes)}
        await db.users.update_one({"_id": user["_id"]}, {"$set": update})
        return None
    await db.users.update_one({"_id": user["_id"]},
                              {"$set": {"failed_logins": 0, "locked_until": None, "last_login_at": now}})
    user["last_login_at"] = now
    return user


async def update_user(db, user_id: str, data: UserUpdate, acting_user: dict) -> dict:
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No changes supplied")
    if str(acting_user["_id"]) == user_id and (changes.get("role", "admin") != "admin"
                                               or changes.get("is_active") is False):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot demote or deactivate your own account")
    if "role" in changes:
        changes["role"] = Role(changes["role"]).value
    update: dict = {"$set": changes | {"updated_at": utcnow()}}
    if "role" in changes or changes.get("is_active") is False:
        update["$inc"] = {"token_version": 1}  # revoke existing sessions
    res = await db.users.find_one_and_update({"_id": oid(user_id)}, update, return_document=True)
    if res is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return res


async def set_password(db, user_id, new_password: str) -> None:
    await db.users.update_one({"_id": user_id}, {
        "$set": {"password_hash": hash_password(new_password), "updated_at": utcnow()},
        "$inc": {"token_version": 1}})


async def ensure_bootstrap_admin(db) -> None:
    s = get_settings()
    if not (s.bootstrap_admin_email and s.bootstrap_admin_password):
        return
    if await db.users.count_documents({"role": "admin"}) > 0:
        return
    await create_user(db, UserCreate(email=s.bootstrap_admin_email, full_name="Administrator",
                                     role=Role.ADMIN, password=s.bootstrap_admin_password))
