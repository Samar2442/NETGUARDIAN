import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Any, Dict, List, Optional
from app.database.session import get_db
from app.models import User, AuditLog, UserSession, RefreshToken
from app.schemas import Token, LoginRequest, UserResponse, UserCreate, RefreshTokenRequest, ChangePasswordRequest
from app.core.security import (
    verify_password,
    create_access_token,
    decode_access_token,
    get_password_hash,
    DUMMY_BCRYPT_HASH
)
from app.core.config import settings
from app.core.rate_limit import (
    login_rate_limiter,
    get_client_ip,
    normalize_username
)
from app.core.dependencies import (
    get_current_user,
    oauth2_scheme,
    require_role,
    require_admin,
    require_engineer
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post("/login", response_model=Token)
def login(
    login_data: LoginRequest,
    db: Session = Depends(get_db),
    request: Request = None,
):
    """
    Authenticate user, enforce brute-force rate limiting, and issue a hardened JWT.
    Returns 401 with identical generic error for non-existent users and incorrect passwords.
    Returns 429 with Retry-After header when rate limit is exceeded.
    """
    client_ip = get_client_ip(request) if request else "127.0.0.1"
    norm_username = normalize_username(login_data.username)

    # 1. Brute-Force Rate Limiting (IP and Username checks)
    ip_blocked, ip_retry = login_rate_limiter.is_blocked(f"ip:{client_ip}")
    user_blocked, user_retry = login_rate_limiter.is_blocked(f"user:{norm_username}")

    if ip_blocked or user_blocked:
        retry_after = max(ip_retry, user_retry)
        audit = AuditLog(
            username=norm_username,
            action="LOGIN_RATE_LIMITED",
            resource_type="AUTH",
            resource_id="LOGIN_ENDPOINT",
            ip_address=client_ip,
            details={"retry_after": retry_after},
            status="WARNING"
        )
        db.add(audit)
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)}
        )

    # 2. Case-insensitive user lookup
    user = db.query(User).filter(func.lower(User.username) == norm_username).first()

    # 3. Credential verification with constant-time comparison and dummy-hash timing attack mitigation
    if user:
        is_pw_valid = verify_password(login_data.password, user.hashed_password)
    else:
        # Run dummy bcrypt check so invalid usernames take identical execution time (~240ms)
        verify_password(login_data.password, DUMMY_BCRYPT_HASH)
        is_pw_valid = False

    if not user or not is_pw_valid or not user.is_active:
        # Record failure for both IP and Username
        login_rate_limiter.record_failure(f"ip:{client_ip}")
        login_rate_limiter.record_failure(f"user:{norm_username}")

        # Audit log failure (NEVER log the password or plaintext secret)
        audit = AuditLog(
            username=norm_username,
            action="USER_LOGIN_FAILED",
            resource_type="AUTH",
            resource_id="LOGIN_ENDPOINT",
            ip_address=client_ip,
            details={"reason": "INVALID_CREDENTIALS"},
            status="FAILED"
        )
        db.add(audit)
        db.commit()

        # Generic public error: never reveal whether the username exists
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )

    # 4. Success: Reset failed attempt counters
    login_rate_limiter.reset(f"ip:{client_ip}")
    login_rate_limiter.reset(f"user:{norm_username}")

    access_token = create_access_token(subject=user.username, role=user.role)
    decoded = decode_access_token(access_token)
    jti = decoded["jti"]
    now_utc = datetime.now(timezone.utc)
    sess = UserSession(
        user_id=user.id,
        username=user.username,
        jti=jti,
        ip_address=client_ip,
        user_agent=(request.headers.get("user-agent", "")[:250] if request else None),
        expires_at=now_utc + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    db.add(sess)
    db.flush()

    raw_refresh = secrets.token_urlsafe(48)
    refresh_hash = hashlib.sha256(raw_refresh.encode("utf-8")).hexdigest()
    rt = RefreshToken(
        session_id=sess.id,
        user_id=user.id,
        token_hash=refresh_hash,
        family_id=str(uuid.uuid4()),
        expires_at=now_utc + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(rt)

    # 5. Audit log successful login
    audit = AuditLog(
        username=user.username,
        action="USER_LOGIN",
        resource_type="AUTH",
        resource_id=user.id,
        ip_address=client_ip,
        details={"role": user.role, "session_id": sess.id},
        status="SUCCESS"
    )
    db.add(audit)
    db.commit()

    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "role": user.role,
        "username": user.username
    }

@router.post("/token", response_model=Token)
def login_for_access_token(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
    request: Request = None,
):
    """OAuth2 compatible token login endpoint with rate limiting."""
    return login(LoginRequest(username=form_data.username, password=form_data.password), db=db, request=request)

@router.get("/me", response_model=UserResponse)
def read_users_me(current_user: User = Depends(get_current_user)):
    """Retrieve authenticated user details."""
    return current_user


@router.post("/refresh", response_model=Token)
def refresh_session_token(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
    request: Request = None,
):
    """Rotate refresh token and issue a new JWT; revokes entire family on reuse detection."""
    token_hash = hashlib.sha256(payload.refresh_token.encode("utf-8")).hexdigest()
    rt = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    if not rt:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    exp = rt.expires_at.replace(tzinfo=None) if rt.expires_at and rt.expires_at.tzinfo else rt.expires_at

    # Reuse detection: if already used or revoked, revoke entire family & associated sessions!
    if rt.is_used or rt.is_revoked:
        db.query(RefreshToken).filter(RefreshToken.family_id == rt.family_id).update(
            {"is_revoked": True}, synchronize_session=False
        )
        fam_sess_ids = [r.session_id for r in db.query(RefreshToken.session_id).filter(RefreshToken.family_id == rt.family_id).all()]
        if fam_sess_ids:
            db.query(UserSession).filter(UserSession.id.in_(fam_sess_ids)).update(
                {"is_revoked": True, "revoked_reason": "REFRESH_TOKEN_REUSE_DETECTED", "revoked_at": now_naive},
                synchronize_session=False,
            )
        db.add(AuditLog(
            username=str(rt.user_id),
            action="REFRESH_TOKEN_REUSE_DETECTED",
            resource_type="AUTH",
            resource_id=rt.family_id,
            status="FAILED",
        ))
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token reuse detected; session revoked")

    if exp and exp < now_naive:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")

    user = db.query(User).filter(User.id == rt.user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")

    # Mark old refresh token used & revoke old session jti
    rt.is_used = True
    old_sess = db.query(UserSession).filter(UserSession.id == rt.session_id).first()
    if old_sess:
        old_sess.is_revoked = True
        old_sess.revoked_reason = "REFRESH_ROTATED"
        old_sess.revoked_at = now_naive

    new_access = create_access_token(subject=user.username, role=user.role)
    new_jti = decode_access_token(new_access)["jti"]
    new_sess = UserSession(
        user_id=user.id,
        username=user.username,
        jti=new_jti,
        ip_address=get_client_ip(request) if request else "127.0.0.1",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    db.add(new_sess)
    db.flush()

    new_raw_refresh = secrets.token_urlsafe(48)
    new_rt = RefreshToken(
        session_id=new_sess.id,
        user_id=user.id,
        token_hash=hashlib.sha256(new_raw_refresh.encode("utf-8")).hexdigest(),
        family_id=rt.family_id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(new_rt)
    db.commit()

    return {
        "access_token": new_access,
        "refresh_token": new_raw_refresh,
        "token_type": "bearer",
        "role": user.role,
        "username": user.username,
    }


@router.post("/logout")
def logout_current_session(
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Revoke the caller's current JWT session and associated refresh tokens."""
    payload = decode_access_token(token)
    jti = payload.get("jti") if payload else None
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    if jti:
        sess = db.query(UserSession).filter(UserSession.jti == jti).first()
        if sess:
            sess.is_revoked = True
            sess.revoked_reason = "LOGOUT"
            sess.revoked_at = now_naive
            db.query(RefreshToken).filter(RefreshToken.session_id == sess.id).update(
                {"is_revoked": True}, synchronize_session=False
            )
    db.add(AuditLog(
        username=current_user.username,
        action="USER_LOGOUT",
        resource_type="AUTH",
        resource_id=current_user.id,
        status="SUCCESS",
    ))
    db.commit()
    return {"status": "logged_out"}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Update password and revoke all active sessions for this user."""
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    current_user.hashed_password = get_password_hash(payload.new_password)
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    db.query(UserSession).filter(UserSession.user_id == current_user.id, UserSession.is_revoked == False).update(
        {"is_revoked": True, "revoked_reason": "PASSWORD_CHANGED", "revoked_at": now_naive},
        synchronize_session=False,
    )
    db.query(RefreshToken).filter(RefreshToken.user_id == current_user.id).update(
        {"is_revoked": True}, synchronize_session=False
    )
    db.add(AuditLog(
        username=current_user.username,
        action="PASSWORD_CHANGED_SESSIONS_REVOKED",
        resource_type="AUTH",
        resource_id=current_user.id,
        status="SUCCESS",
    ))
    db.commit()
    return {"status": "password_updated", "sessions_revoked": True}


@router.get("/sessions")
def list_active_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    """List concurrent sessions (own sessions for users, or all active sessions for admin)."""
    q = db.query(UserSession).filter(UserSession.is_revoked == False)
    if current_user.role != "admin":
        q = q.filter(UserSession.user_id == current_user.id)
    rows = q.order_by(UserSession.created_at.desc()).limit(100).all()
    return [
        {
            "id": s.id,
            "user_id": s.user_id,
            "username": s.username,
            "ip_address": s.ip_address,
            "created_at": s.created_at.isoformat() if s.created_at else None,
            "last_seen_at": s.last_seen_at.isoformat() if s.last_seen_at else None,
            "expires_at": s.expires_at.isoformat() if s.expires_at else None,
        }
        for s in rows
    ]


@router.post("/sessions/{session_id}/revoke")
def revoke_session_by_id(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    sess = db.query(UserSession).filter(UserSession.id == session_id).first()
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found")
    if current_user.role != "admin" and sess.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Forbidden: cannot revoke another user's session")
    sess.is_revoked = True
    sess.revoked_reason = f"REVOKED_BY_{current_user.username}"
    sess.revoked_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.query(RefreshToken).filter(RefreshToken.session_id == sess.id).update(
        {"is_revoked": True}, synchronize_session=False
    )
    db.add(AuditLog(
        username=current_user.username,
        action="SESSION_REVOKED",
        resource_type="AUTH",
        resource_id=sess.id,
        status="SUCCESS",
    ))
    db.commit()
    return {"status": "revoked", "session_id": sess.id}


@router.post("/users/{user_id}/revoke-sessions")
def admin_revoke_user_sessions(
    user_id: str,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    count = db.query(UserSession).filter(UserSession.user_id == user_id, UserSession.is_revoked == False).update(
        {"is_revoked": True, "revoked_reason": f"ADMIN_REVOKED_BY_{current_user.username}", "revoked_at": now_naive},
        synchronize_session=False,
    )
    db.query(RefreshToken).filter(RefreshToken.user_id == user_id).update(
        {"is_revoked": True}, synchronize_session=False
    )
    db.add(AuditLog(
        username=current_user.username,
        action="ADMIN_USER_SESSIONS_REVOKED",
        resource_type="AUTH",
        resource_id=user_id,
        details={"revoked_count": count},
        status="SUCCESS",
    ))
    db.commit()
    return {"status": "revoked", "user_id": user_id, "revoked_count": count}
