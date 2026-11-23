from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from datetime import datetime, timezone, timedelta
from typing import Any, Optional

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.database import get_db
from api.models import User
from api.rate_limit import limiter
from passlib.context import CryptContext

logger = logging.getLogger("api.auth")
audit_logger = logging.getLogger("audit.auth")

# ── Password hashing context (PBKDF2-SHA256) ─────────────────────────────────
pwd_context = CryptContext(
    schemes=["pbkdf2_sha256", "sha256_crypt"],
    default="pbkdf2_sha256",
    pbkdf2_sha256__default_rounds=310000,
)

# ── Security scheme ──────────────────────────────────────────────────────────
bearer_scheme = HTTPBearer(auto_error=False)


# ── Helpers ──────────────────────────────────────────────────────────────────


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _client_ip(request: Request) -> str:
    xff = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if xff:
        return xff
    if request.client and request.client.host:
        return str(request.client.host)
    return "unknown"


def _auth_enabled() -> bool:
    val = os.getenv("ECOAIMS_AUTH_ENABLED", "false").strip().lower()
    return val in {"1", "true", "yes", "y", "on"}


def _auth_secret() -> bytes:
    secret = os.getenv("ECOAIMS_AUTH_SECRET", "").strip()
    if not secret:
        secret = "dev-insecure-ecoaims-auth-secret"
    return secret.encode("utf-8")


def _jwt_algorithm() -> str:
    return os.getenv("ECOAIMS_JWT_ALGORITHM", "HS256").strip()


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64url_decode(s: str) -> bytes:
    pad = "=" * ((4 - (len(s) % 4)) % 4)
    return base64.urlsafe_b64decode((s + pad).encode("ascii"))


def _session_ttl_s() -> int:
    return int(os.getenv("ECOAIMS_SESSION_TTL_S", "86400") or "86400")


# ── Static demo users ────────────────────────────────────────────────────────

DEMO_USERS: dict[str, dict[str, str]] = {
    "energy_manager": {
        "password": "EnergyMan123",
        "display_name": "Energy Manager",
        "role": "energy_manager",
    },
    "facility_operator": {
        "password": "EnergyMan123",
        "display_name": "Facility Operator",
        "role": "facility_operator",
    },
    "researcher": {
        "password": "EnergyMan123",
        "display_name": "Researcher",
        "role": "researcher",
    },
    "auditor": {
        "password": "EnergyMan123",
        "display_name": "Auditor",
        "role": "auditor",
    },
}


def _verify_demo_user(username: str, password: str) -> dict[str, str] | None:
    """Check credentials against static demo users. Returns user info dict or None."""
    user = DEMO_USERS.get(username)
    if user is None:
        return None
    if not hmac.compare_digest(str(password), str(user["password"])):
        return None
    return {
        "username": username,
        "display_name": user["display_name"],
        "role": user["role"],
    }


# ── Database user verification ────────────────────────────────────────────────


def _verify_db_user(db: Session, username: str, password: str) -> dict[str, str] | None:
    """
    Check credentials against the database users table.
    Uses passlib CryptContext (PBKDF2-SHA256) for hash verification.
    Returns user info dict or None.
    """
    user = db.query(User).filter(User.username == username, User.is_active.is_(True)).first()
    if user is None:
        return None
    try:
        valid = pwd_context.verify(password, user.password_hash)
    except Exception:
        valid = False
    if not valid:
        return None
    return {
        "username": user.username,
        "display_name": user.display_name or user.username,
        "role": user.role,
    }


# ── JWT token helpers ────────────────────────────────────────────────────────


def _create_jwt(payload: dict[str, Any], ttl_s: int | None = None) -> str:
    """Create a JWT-like signed token (HMAC-SHA256)."""
    if ttl_s is None:
        ttl_s = _session_ttl_s()
    now = int(time.time())
    jwt_payload = {
        "sub": payload.get("sub", ""),
        "role": payload.get("role", ""),
        "name": payload.get("name", ""),
        "iat": now,
        "exp": now + ttl_s,
        "jti": secrets.token_urlsafe(16),
    }
    # JWT header
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    # JWT payload
    body = _b64url(json.dumps(jwt_payload, separators=(",", ":")).encode("utf-8"))
    # Signature
    signing_input = f"{header}.{body}".encode("utf-8")
    sig = _b64url(hmac.new(_auth_secret(), signing_input, hashlib.sha256).digest())
    return f"{header}.{body}.{sig}"


def _decode_jwt(token: str) -> dict[str, Any]:
    """Decode and verify a JWT token. Returns the payload dict."""
    try:
        parts = str(token or "").split(".")
        if len(parts) != 3:
            raise ValueError("invalid_token_structure")
        header_b64, body_b64, sig_b64 = parts
        # Verify signature
        signing_input = f"{header_b64}.{body_b64}".encode("utf-8")
        expected_sig = _b64url(hmac.new(_auth_secret(), signing_input, hashlib.sha256).digest())
        if not hmac.compare_digest(expected_sig, sig_b64):
            raise ValueError("signature_mismatch")
        payload = json.loads(_b64url_decode(body_b64).decode("utf-8"))
        # Check expiration
        exp = int(payload.get("exp") or 0)
        if int(time.time()) > exp:
            raise ValueError("token_expired")
        return payload
    except (ValueError, json.JSONDecodeError, Exception) as e:
        raise HTTPException(status_code=401, detail=f"invalid_token: {e}")


# ── Pydantic models ──────────────────────────────────────────────────────────


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_s: int


class TokenRefreshResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_s: int


class UserInfo(BaseModel):
    username: str
    display_name: str
    role: str


class MeResponse(BaseModel):
    user: UserInfo


# ── Auth dependency ──────────────────────────────────────────────────────────


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> dict[str, Any]:
    """
    FastAPI dependency that extracts and validates the current user from the JWT.
    If ECOAIMS_AUTH_ENABLED is false, returns a default admin user (bypass).
    """
    if not _auth_enabled():
        return {
            "sub": "admin",
            "role": "energy_manager",
            "name": "Admin (Auth Disabled)",
        }

    # Try Authorization header first
    token: str | None = None
    if credentials is not None:
        token = credentials.credentials

    # Fallback to cookie
    if not token:
        token = request.cookies.get("ecoaims_session")

    if not token:
        raise HTTPException(status_code=401, detail="authentication_required")

    payload = _decode_jwt(token)
    return payload


def require_role(*roles: str):
    """
    Factory for role-based access control dependency.
    Usage: `Depends(require_role("energy_manager", "auditor"))`
    """
    async def role_checker(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        user_role = current_user.get("role", "")
        if user_role not in roles:
            raise HTTPException(
                status_code=403,
                detail=f"forbidden: requires one of {roles}, got {user_role}",
            )
        return current_user
    return role_checker


# ── Route registration ───────────────────────────────────────────────────────


def register_auth_routes(app: FastAPI) -> None:
    """Register all authentication-related routes on the FastAPI app."""

    # ── GET /api/auth/health ──────────────────────────────────────────────
    @app.get("/api/auth/health")
    def auth_health():
        import sqlite3
        from api.database import SQLALCHEMY_DATABASE_URL
        db_path = SQLALCHEMY_DATABASE_URL.replace("sqlite:///", "")
        import os
        exists = os.path.exists(db_path)
        user_count = 0
        if exists:
            try:
                con = sqlite3.connect(db_path)
                user_count = con.execute(
                    "SELECT COUNT(*) FROM users WHERE is_active=1"
                ).fetchone()[0]
                con.close()
            except Exception:
                pass
        return {
            "auth_enabled": _auth_enabled(),
            "db_path": db_path,
            "db_exists": exists,
            "active_user_count": user_count,
            "status": "ok" if user_count > 0 else "no_users"
        }

    # ── POST /api/auth/login ──────────────────────────────────────────────
    @app.post("/api/auth/login", response_model=LoginResponse)
    @app.post("/api/v1/auth/login", response_model=LoginResponse)
    @limiter.limit("10/15minute")
    async def auth_login(request: Request):
        """Authenticate with username/password and receive a JWT token."""
        ip = _client_ip(request)
        ts = _utc_now_iso()

        ct = (request.headers.get("content-type") or "").lower()
        body: dict[str, Any] = {}
        if "application/json" in ct:
            try:
                body = await request.json()
            except Exception:
                pass
        else:
            try:
                form = await request.form()
                body = dict(form)
            except Exception:
                pass

        username = str(body.get("username") or "").strip()
        password = str(body.get("password") or "").strip()

        if not username or not password:
            audit_logger.warning("auth_attempt ip=%s ts=%s ok=false reason=missing_fields", ip, ts)
            raise HTTPException(status_code=400, detail="username_and_password_required")

        # Try demo users first (fast path for hardcoded users)
        user_info = _verify_demo_user(username, password)

        # Fallback to database users
        if user_info is None:
            db = next(get_db())
            try:
                user_info = _verify_db_user(db, username, password)
            finally:
                db.close()

        if user_info is None:
            audit_logger.warning("auth_attempt ip=%s ts=%s ok=false reason=invalid_credentials user=%s", ip, ts, username)
            raise HTTPException(status_code=401, detail="invalid_credentials")

        ttl_s = _session_ttl_s()
        token = _create_jwt({
            "sub": user_info["username"],
            "role": user_info["role"],
            "name": user_info["display_name"],
        }, ttl_s=ttl_s)

        secure_cookie = (request.headers.get("x-forwarded-proto") or "").lower() == "https" or request.url.scheme == "https"
        resp = JSONResponse(
            status_code=200,
            content=LoginResponse(access_token=token, expires_in_s=ttl_s).model_dump(),
        )
        resp.set_cookie(
            "ecoaims_session",
            token,
            max_age=ttl_s,
            httponly=True,
            secure=secure_cookie,
            samesite="strict",
            path="/",
        )
        audit_logger.info("auth_attempt ip=%s ts=%s ok=true user=%s role=%s", ip, ts, username, user_info["role"])
        logger.info("auth_login ok=true ip=%s user=%s role=%s", ip, username, user_info["role"])
        return resp

    # ── GET /api/auth/me ──────────────────────────────────────────────────
    @app.get("/api/auth/me", response_model=MeResponse)
    @app.get("/api/v1/auth/me", response_model=MeResponse)
    async def auth_me(current_user: dict[str, Any] = Depends(get_current_user)):
        """Return the current authenticated user's profile."""
        return MeResponse(
            user=UserInfo(
                username=current_user.get("sub", "unknown"),
                display_name=current_user.get("name", ""),
                role=current_user.get("role", "viewer"),
            )
        )

    # ── POST /api/auth/refresh ────────────────────────────────────────────
    @app.post("/api/auth/refresh", response_model=TokenRefreshResponse)
    @app.post("/api/v1/auth/refresh", response_model=TokenRefreshResponse)
    async def auth_refresh(current_user: dict[str, Any] = Depends(get_current_user)):
        """Refresh the JWT token (extend its lifetime)."""
        ttl_s = _session_ttl_s()
        new_token = _create_jwt({
            "sub": current_user.get("sub", ""),
            "role": current_user.get("role", ""),
            "name": current_user.get("name", ""),
        }, ttl_s=ttl_s)
        return TokenRefreshResponse(access_token=new_token, expires_in_s=ttl_s)

    # ── POST /api/auth/logout ─────────────────────────────────────────────
    @app.post("/api/auth/logout")
    @app.post("/api/v1/auth/logout")
    async def auth_logout():
        """Logout by clearing the session cookie (client-side)."""
        resp = JSONResponse(status_code=200, content={"detail": "logged_out"})
        resp.delete_cookie("ecoaims_session", path="/")
        return resp


# ── Public health endpoint (no auth required) ─────────────────────────────
from fastapi import APIRouter as _AR
_pub = _AR()

@_pub.get("/health")
async def public_health():
    return {
        "status": "ok",
        "schema": "startup_info_v1",
        "contract_version": "2026-03-13",
        "server_role": "canonical_backend",
        "repo_id": "ECO_AIMS",
        "repo": "ECO_AIMS"
    }
