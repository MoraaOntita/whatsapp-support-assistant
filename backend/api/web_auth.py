from fastapi import APIRouter, HTTPException, Depends, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr
from datetime import datetime, timedelta
from jose import jwt
import bcrypt
import logging
import os
import uuid

from ..dependencies.supabase_client import supabase
from ..dependencies.auth import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()

# ------------------------
# Config
# ------------------------
SECRET_KEY = os.getenv("JWT_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY environment variable is not set. Set it in Render.")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 hours

# ------------------------
# Schemas
# ------------------------
class SignupRequest(BaseModel):
    email: EmailStr
    password: str

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

# ------------------------
# Helper Functions
# ------------------------
def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

async def get_user_by_email(email: str):
    try:
        response = supabase.table("users").select("*").eq("email", email).execute()
        if response.data and len(response.data) > 0:
            return response.data[0]
        return None
    except Exception as e:
        logger.error(f"Error fetching user by email: {e}")
        raise HTTPException(status_code=500, detail="Database error")

async def insert_user(email: str, password_hash: str):
    try:
        user_id = str(uuid.uuid4())
        response = supabase.table("users").insert({
            "id": user_id,
            "email": email,
            "password_hash": password_hash,
            "registered": True
        }).execute()
        return response.data[0] if response.data else None
    except Exception as e:
        logger.error(f"Error inserting new user: {e}")
        raise HTTPException(status_code=500, detail="Database error")

# ------------------------
# Routes
# ------------------------

@router.post("/signup")
async def signup(payload: SignupRequest):
    existing_user = await get_user_by_email(payload.email)
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")

    # Hash password
    hashed_pw = bcrypt.hashpw(payload.password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    # Insert user
    user = await insert_user(payload.email, hashed_pw)
    if not user:
        raise HTTPException(status_code=500, detail="Failed to create user")

    # Create JWT token
    access_token = create_access_token(
        data={"sub": user["id"], "email": user["email"]},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    # Return cookie
    response = JSONResponse(content={"status": "ok"})
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,      # secure from JS access
        secure=True,        # must be HTTPS in prod
        samesite="None",    # cross-site (WordPress + backend)
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/"
    )
    return response


@router.post("/login")
async def login(payload: LoginRequest):
    user = await get_user_by_email(payload.email)
    if not user or "password_hash" not in user:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if not bcrypt.checkpw(payload.password.encode("utf-8"), user["password_hash"].encode("utf-8")):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    # Issue JWT
    access_token = create_access_token(
        data={"sub": user["id"], "email": user["email"]},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    # Return cookie
    response = JSONResponse(content={"status": "ok"})
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=True,
        samesite="None",
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/"
    )
    return response


@router.get("/validate")
async def validate_user(user: dict = Depends(get_current_user)):
    """Check if cookie or header JWT is still valid."""
    return {"status": "valid", "user": {"id": user["id"], "email": user["email"]}}


@router.post("/logout")
async def logout(response: Response):
    """Clear the access_token cookie to logout the user."""
    response = JSONResponse(content={"status": "logged_out"})
    response.delete_cookie(
        key="access_token",
        path="/"
    )
    return response
