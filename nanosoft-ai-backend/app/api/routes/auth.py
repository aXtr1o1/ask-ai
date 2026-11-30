"""
Authentication routes for IQQRA AI and SmartFM platform.
Handles user registration, credential verification, and sessions using schemabreakdown.iqqra_auth_users.
Supports authentication via Username or Email.
"""
import logging
import os
import hmac
import hashlib
import secrets
from typing import Optional
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.api.database.postgres_client import get_db_cursor

logger = logging.getLogger("auth_router")
auth_router = APIRouter()


# ── Password Hashing Helpers (PBKDF2-HMAC-SHA256) ─────────────────────────────
def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a unique random salt."""
    salt = os.urandom(16).hex()
    iterations = 100_000
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations).hex()
    return f"pbkdf2:sha256:{iterations}${salt}${key}"


def verify_password(stored_hash: str, password: str) -> bool:
    """Verify a plain-text password against the stored PBKDF2 hash."""
    try:
        if not stored_hash or "$" not in stored_hash:
            return hmac.compare_digest(stored_hash, password)

        parts = stored_hash.split("$")
        if len(parts) == 3:
            algo_header, salt, key = parts
            iterations = int(algo_header.split(":")[-1])
            check_key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations).hex()
            return hmac.compare_digest(key, check_key)
        return False
    except Exception as e:
        logger.warning(f"Password verification error: {e}")
        return False


# ── Pydantic Request Models ───────────────────────────────────────────────────
class SignUpRequest(BaseModel):
    username: Optional[str] = None
    full_name: Optional[str] = None
    email: Optional[str] = None
    password: str
    organization: str


class LoginRequest(BaseModel):
    username: Optional[str] = None
    email: Optional[str] = None
    password: str


# ── Route Handlers ────────────────────────────────────────────────────────────
@auth_router.post("/auth/signup", summary="Register a new IQQRA operator account")
async def signup(payload: SignUpRequest):
    name = (payload.username or payload.full_name or "").strip()
    raw_password = payload.password
    org = (payload.organization or "").strip()

    if not org:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Organization name is required.",
        )

    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username is required.",
        )

    if not raw_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password is required.",
        )

    if len(raw_password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 6 characters.",
        )

    # Use supplied email or construct standard corporate format
    if payload.email and payload.email.strip():
        email = payload.email.strip().lower()
    else:
        email = f"{name.lower().replace(' ', '')}@smartfm.ae"

    pwd_hash = hash_password(raw_password)

    try:
        with get_db_cursor(commit=True) as cur:
            # Check if username or email already exists
            cur.execute(
                """
                SELECT id FROM schemabreakdown.iqqra_auth_users 
                WHERE LOWER(full_name) = LOWER(%s) OR LOWER(email) = LOWER(%s) 
                LIMIT 1;
                """,
                (name, email),
            )
            if cur.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"An account with username '{name}' or email '{email}' already exists.",
                )

            # Insert new user
            cur.execute(
                """
                INSERT INTO schemabreakdown.iqqra_auth_users (full_name, email, password_hash, organization, is_active)
                VALUES (%s, %s, %s, %s, TRUE)
                RETURNING id, full_name, email, organization, created_at;
                """,
                (name, email, pwd_hash, org),
            )
            row = cur.fetchone()

        logger.info(f"✅ Created new iqqra_auth_user: id={row[0]} username={row[1]} email={row[2]}")

        return {
            "success": True,
            "message": "User registered successfully.",
            "user": {
                "id": row[0],
                "username": row[1],
                "name": row[1],
                "email": row[2],
                "organization": row[3],
                "created_at": str(row[4]),
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to register user: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create user account. Please check database logs.",
        )


@auth_router.post("/auth/login", summary="Authenticate operator credentials via Username or Email")
async def login(payload: LoginRequest):
    identifier = (payload.username or payload.email or "").strip()
    raw_password = payload.password

    if not identifier or not raw_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username and password are required.",
        )

    try:
        with get_db_cursor(commit=True) as cur:
            # Query by full_name (username) OR email
            cur.execute(
                """
                SELECT id, full_name, email, password_hash, organization, is_active
                FROM schemabreakdown.iqqra_auth_users
                WHERE LOWER(full_name) = LOWER(%s) OR LOWER(email) = LOWER(%s)
                LIMIT 1;
                """,
                (identifier, identifier),
            )
            user_row = cur.fetchone()

            if not user_row:
                logger.info(f"Login failed: user '{identifier}' not found")
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid username or password.",
                )

            user_id, full_name, user_email, stored_hash, organization, is_active = user_row

            if not is_active:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="This account has been deactivated. Please contact your administrator.",
                )

            # Validate password
            if not verify_password(stored_hash, raw_password):
                logger.info(f"Login failed: invalid password for user_id={user_id} ('{identifier}')")
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid username or password.",
                )

            # Update last_login_at timestamp
            cur.execute(
                "UPDATE schemabreakdown.iqqra_auth_users SET last_login_at = CURRENT_TIMESTAMP WHERE id = %s;",
                (user_id,),
            )

        # Generate a secure session token
        session_token = f"iqr_{secrets.token_urlsafe(32)}"

        logger.info(f"✅ User logged in: id={user_id} username={full_name}")

        return {
            "success": True,
            "message": "Authentication successful.",
            "token": session_token,
            "user": {
                "id": user_id,
                "username": full_name,
                "name": full_name,
                "email": user_email,
                "organization": organization,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Login error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication failed due to an internal server error.",
        )
