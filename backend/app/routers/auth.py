
import uuid

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db, settings
from app.models import Parent, EmailVerificationToken
from app.schemas.auth import (
    RegisterRequest,
    LoginRequest,
    AuthResponse,
    LoginResponse
)
from app.security import (
    hash_password,
    verify_password,
    generate_verification_token,
    hash_verification_token,
    create_access_token
)


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"]
)


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED
)
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db)
):
    email = str(request.email).strip().lower()

    existing_parent = db.scalar(
        select(Parent).where(Parent.email == email)
    )

    if existing_parent:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists."
        )

    parent = Parent(
        email=email,
        password_hash=hash_password(request.password),
        is_verified=False
    )

    db.add(parent)

    try:
        db.flush()

        raw_token = generate_verification_token()

        verification = EmailVerificationToken(
            parent_id=parent.id,
            token_hash=hash_verification_token(raw_token),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24)
        )

        db.add(verification)
        db.commit()

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists."
        )

    # Development only: replace this with email delivery before launch.
    verification_url = (
        "http://127.0.0.1:8000/api/auth/verify-email"
        f"?token={raw_token}"
    )

    print("\n[DEVELOPMENT EMAIL VERIFICATION]")
    print(verification_url)
    print("[END VERIFICATION LINK]\n")

    return {
        "message": "Registration successful. Check the backend terminal for your development verification link."
    }


@router.get(
    "/verify-email",
    response_model=AuthResponse
)
def verify_email(
    token: str,
    db: Session = Depends(get_db)
):
    token_hash = hash_verification_token(token)

    verification = db.scalar(
        select(EmailVerificationToken).where(
            EmailVerificationToken.token_hash == token_hash
        )
    )

    if not verification or verification.is_used:
        raise HTTPException(
            status_code=400,
            detail="Invalid or already used verification link."
        )

    now = datetime.now(timezone.utc)

    if verification.expires_at <= now:
        raise HTTPException(
            status_code=400,
            detail="Verification link has expired."
        )

    parent = db.get(Parent, verification.parent_id)

    if not parent:
        raise HTTPException(
            status_code=404,
            detail="Parent account not found."
        )

    parent.is_verified = True
    verification.is_used = True

    db.commit()

    return {
        "message": "Email verified successfully. You can now log in."
    }


@router.post(
    "/login",
    response_model=LoginResponse
)
def login(
    request: LoginRequest,
    db: Session = Depends(get_db)
):
    email = str(request.email).strip().lower()

    parent = db.scalar(
        select(Parent).where(Parent.email == email)
    )

    if not parent or not verify_password(
        request.password,
        parent.password_hash
    ):
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password."
        )

    if not parent.is_verified:
        raise HTTPException(
            status_code=403,
            detail="Please verify your email before logging in."
        )

    access_token = create_access_token(parent.id)

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    }
