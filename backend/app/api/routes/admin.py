"""Users, roles, risk-threshold settings and the audit log (administration)."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.api.deps import DB, Pagination, require
from app.ml.prediction import validate_thresholds
from app.core.security import ROLE_DESCRIPTIONS, ROLE_PERMISSIONS, Perm
from app.schemas.auth import PasswordReset, UserCreate, UserOut, UserUpdate
from app.schemas.common import Page
from app.schemas.risk import ThresholdSettings
from app.services import audit, risk, users
from app.utils.mongo import as_utc, oid

router = APIRouter(prefix="/api", tags=["administration"])


@router.get("/roles")
async def roles(_=Depends(require(Perm.MODELS_READ))):
    return [{"role": r.value, "description": ROLE_DESCRIPTIONS[r],
             "permissions": sorted(p.value for p in ROLE_PERMISSIONS[r])} for r in ROLE_PERMISSIONS]


@router.get("/users", response_model=list[UserOut])
async def list_users(db: DB, _=Depends(require(Perm.USERS_MANAGE))):
    return [users.user_out(u) async for u in db.users.find({}).sort("email", 1)]


@router.post("/users", response_model=UserOut, status_code=201)
async def create_user(body: UserCreate, request: Request, db: DB, actor=Depends(require(Perm.USERS_MANAGE))):
    doc = await users.create_user(db, body)
    await audit.record(db, actor=actor["email"], action="user.create", resource="user",
                       resource_id=str(doc["_id"]), details={"email": doc["email"], "role": doc["role"]},
                       request=request)
    return users.user_out(doc)


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(user_id: str, body: UserUpdate, request: Request, db: DB,
                      actor=Depends(require(Perm.USERS_MANAGE))):
    doc = await users.update_user(db, user_id, body, actor)
    await audit.record(db, actor=actor["email"], action="user.update", resource="user", resource_id=user_id,
                       details=body.model_dump(exclude_unset=True, mode="json"), request=request)
    return users.user_out(doc)


@router.post("/users/{user_id}/reset-password", status_code=204)
async def reset_password(user_id: str, body: PasswordReset, request: Request, db: DB,
                         actor=Depends(require(Perm.USERS_MANAGE))):
    target = await db.users.find_one({"_id": oid(user_id)})
    if target is None:
        raise HTTPException(404, "User not found")
    await users.set_password(db, target["_id"], body.new_password)
    await audit.record(db, actor=actor["email"], action="user.reset_password", resource="user",
                       resource_id=user_id, request=request)


@router.get("/settings/thresholds")
async def get_thresholds(db: DB, _=Depends(require(Perm.MODELS_READ))):
    return await risk.threshold_settings(db)


@router.post("/settings/thresholds/preview")
async def preview_thresholds(body: ThresholdSettings, _=Depends(require(Perm.SETTINGS_MANAGE))):
    """Validate proposed cut-offs against held-out test predictions, without saving."""
    return {stage: validate_thresholds(risk.store().get(stage).metadata, pair["medium"], pair["high"])
            for stage, pair in body.model_dump().items()}


@router.put("/settings/thresholds")
async def put_thresholds(body: ThresholdSettings, request: Request, db: DB,
                         actor=Depends(require(Perm.SETTINGS_MANAGE))):
    result = await risk.save_thresholds(db, body.model_dump(), actor["email"])
    await audit.record(db, actor=actor["email"], action="settings.thresholds", details=body.model_dump(),
                       request=request)
    return result


@router.get("/audit-logs", response_model=Page[dict])
async def audit_logs(db: DB, paging: Pagination, actor: str | None = None, action: str | None = None,
                     since: datetime | None = Query(None), _=Depends(require(Perm.AUDIT_READ))):
    page, size = paging
    filt: dict = {}
    if actor:
        filt["actor"] = actor.lower()
    if action:
        filt["action"] = {"$regex": f"^{action.replace('.', '[.]')}"}
    if since:
        filt["at"] = {"$gte": since}
    total = await db.audit_logs.count_documents(filt)
    docs = await db.audit_logs.find(filt).sort("at", -1).skip((page - 1) * size).limit(size).to_list(None)
    items = [{"id": str(d["_id"]), "at": as_utc(d["at"]), "actor": d["actor"], "action": d["action"],
              "resource": d.get("resource"), "resource_id": d.get("resource_id"), "outcome": d["outcome"],
              "details": d.get("details", {}), "ip": d.get("ip")} for d in docs]
    return Page(items=items, total=total, page=page, page_size=size)
