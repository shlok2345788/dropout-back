from fastapi import APIRouter, HTTPException, Request, status

from app.api.deps import DB, CurrentUser
from app.core.security import create_access_token, verify_password
from app.schemas.auth import LoginRequest, PasswordChange, TokenResponse, UserOut
from app.services import audit, users

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, request: Request, db: DB):
    try:
        user = await users.authenticate(db, body.email, body.password)
    except HTTPException:
        await audit.record(db, actor=body.email.lower(), action="auth.login", outcome="locked", request=request)
        raise
    if user is None:
        await audit.record(db, actor=body.email.lower(), action="auth.login", outcome="failure", request=request)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    token, expires = create_access_token(user["email"], user["role"], user.get("token_version", 0))
    await audit.record(db, actor=user["email"], action="auth.login", request=request)
    return TokenResponse(access_token=token, expires_in=expires, user=users.user_out(user))


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser):
    return users.user_out(user)


@router.post("/change-password", status_code=204)
async def change_password(body: PasswordChange, user: CurrentUser, request: Request, db: DB):
    if not verify_password(body.current_password, user["password_hash"]):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    await users.set_password(db, user["_id"], body.new_password)
    await audit.record(db, actor=user["email"], action="auth.change_password", request=request)
