"""
Auth router — exact same contract as the Node.js backend.
POST /api/auth/signUp
POST /api/auth/login
POST /api/auth/logout
GET  /api/auth/verify
POST /api/auth/forgot-password
POST /api/auth/change-password
"""
import logging
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.db.models.user import User
from app.core.security import hash_password, verify_password, create_access_token
from app.core.config import get_settings
from app.schemas.auth import SignUpRequest, LoginRequest, ForgotPasswordRequest, ChangePasswordRequest, AuthResponse, UserOut
from app.routers.deps import get_current_user
from slowapi import Limiter
from slowapi.util import get_remote_address

logger = logging.getLogger(__name__)
settings = get_settings()
router = APIRouter(prefix="/auth", tags=["auth"])
limiter = Limiter(key_func=get_remote_address)

COOKIE_MAX_AGE = settings.jwt_expire_days * 24 * 3600


def _set_cookie(response: Response, token: str):
    response.set_cookie(
        key="token",
        value=token,
        httponly=True,
        secure=False,
        samesite="lax",
        path="/",
        max_age=COOKIE_MAX_AGE,
    )


def _safe_user(user: User) -> dict:
    return {"id": user.id, "username": user.username, "email": user.email,
            "created_at": user.created_at}


@router.post("/signUp", response_model=AuthResponse)
@limiter.limit("10/minute")
async def sign_up(request: Request, body: SignUpRequest, response: Response, db: Session = Depends(get_db)):
    existing = db.query(User).filter_by(email=body.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="User Already Exist")

    user = User(
        username=body.username,
        email=body.email,
        password=hash_password(body.password),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Auto-create portfolio
    try:
        from app.services.trading_engine import ensure_portfolio
        ensure_portfolio(user.id, db)
    except Exception:
        pass

    token = create_access_token(user.id)
    _set_cookie(response, token)
    return AuthResponse(message="Sign Up Successfull", success=True,
                        user=UserOut.model_validate(user), token=token)


@router.post("/login", response_model=AuthResponse)
@limiter.limit("15/minute")
async def login(request: Request, body: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=body.email).first()
    # Generic error — don't reveal whether email exists
    if not user or not verify_password(body.password, user.password):
        raise HTTPException(status_code=400, detail="Invalid email or password")

    token = create_access_token(user.id)
    _set_cookie(response, token)
    return AuthResponse(message="User Successfully Login", success=True,
                        user=UserOut.model_validate(user), token=token)


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie("token", path="/")
    return {"message": "User Logged Out Successfully", "success": True}


@router.get("/verify")
async def verify(request: Request, db: Session = Depends(get_db)):
    """Matches the Node.js GET /api/auth/verify contract."""
    from app.core.security import get_token_from_request, decode_token
    token = get_token_from_request(request)
    if not token:
        raise HTTPException(status_code=401, detail="Token not found")
    payload = decode_token(token)
    user = db.query(User).filter_by(id=payload.get("id"), is_active=True).first()
    if not user:
        raise HTTPException(status_code=400, detail="User not found in database.")
    return {"message": "User found", "success": True, "user": _safe_user(user)}


@router.post("/forgot-password")
@limiter.limit("5/minute")
async def forgot_password(request: Request, body: ForgotPasswordRequest, db: Session = Depends(get_db)):
    # Always return success — never reveal whether email exists
    user = db.query(User).filter_by(email=body.email).first()
    if user and settings.environment == "development":
        import secrets
        token = secrets.token_urlsafe(32)
        logger.info("[DEV] Password reset token for %s: %s", body.email, token)
    return {"message": "If an account with that email exists, a reset link has been sent.", "success": True}


@router.post("/change-password")
async def change_password(body: ChangePasswordRequest,
                          current_user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    if not verify_password(body.current_password, current_user.password):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    current_user.password = hash_password(body.new_password)
    db.commit()
    return {"message": "Password updated successfully", "success": True}


@router.get("/me")
async def me(current_user: User = Depends(get_current_user)):
    return {"success": True, "user": _safe_user(current_user)}
