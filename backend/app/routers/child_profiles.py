
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_parent
from app.models import Parent, ChildProfile
from app.schemas.child_profile import (
    ChildProfileCreate,
    ChildProfileResponse
)


router = APIRouter(
    prefix="/api/child-profiles",
    tags=["Child Profiles"]
)


@router.post(
    "/",
    response_model=ChildProfileResponse,
    status_code=status.HTTP_201_CREATED
)
def create_child_profile(
    request: ChildProfileCreate,
    db: Session = Depends(get_db),
    current_parent: Parent = Depends(get_current_parent)
):
    # Validate nickname
    if not request.nickname.strip():
        raise HTTPException(
            status_code=422,
            detail="Nickname cannot be empty."
        )

    # Lock parent row to prevent concurrent profile creation
    parent = db.scalar(
        select(Parent)
        .where(Parent.id == current_parent.id)
        .with_for_update()
    )

    if not parent:
        raise HTTPException(
            status_code=404,
            detail="Parent account not found."
        )

    # Retrieve existing profiles
    existing_profiles = db.scalars(
        select(ChildProfile).where(
            ChildProfile.parent_id == parent.id
        )
    ).all()

    # Enforce maximum two profiles
    if len(existing_profiles) >= 2:
        raise HTTPException(
            status_code=400,
            detail="Maximum of two child profiles allowed."
        )

    # Prevent duplicate profile slots
    if any(
        profile.profile_slot == request.profile_slot
        for profile in existing_profiles
    ):
        raise HTTPException(
            status_code=409,
            detail=f"Profile {request.profile_slot} already exists."
        )

    # Create child profile
    child_profile = ChildProfile(
        parent_id=parent.id,
        profile_slot=request.profile_slot,
        nickname=request.nickname.strip(),
        age_band=request.age_band,
        avatar_appearance=request.avatar_appearance,
        outfit=request.outfit
    )

    db.add(child_profile)
    db.commit()
    db.refresh(child_profile)

    return child_profile


@router.get(
    "/",
    response_model=list[ChildProfileResponse]
)
def get_child_profiles(
    db: Session = Depends(get_db),
    current_parent: Parent = Depends(get_current_parent)
):
    profiles = db.scalars(
        select(ChildProfile)
        .where(ChildProfile.parent_id == current_parent.id)
        .order_by(ChildProfile.profile_slot)
    ).all()

    return profiles


@router.delete("/{profile_id}")
def delete_child_profile(
    profile_id: UUID,
    db: Session = Depends(get_db),
    current_parent: Parent = Depends(get_current_parent)
):
    profile = db.scalar(
        select(ChildProfile).where(
            ChildProfile.id == profile_id,
            ChildProfile.parent_id == current_parent.id
        )
    )

    if not profile:
        raise HTTPException(
            status_code=404,
            detail="Child profile not found."
        )

    db.delete(profile)
    db.commit()

    return {
        "message": "Child profile deleted successfully."
    }
