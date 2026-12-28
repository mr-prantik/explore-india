
import math
import random
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.quiz_questions import QUIZ_QUESTIONS
from app.database import get_db
from app.dependencies import get_current_parent
from app.models.child_profile import ChildProfile
from app.models.passport_stamp import PassportStamp
from app.models.quiz_attempt import QuizAttempt


router = APIRouter(
    prefix="/api/quiz",
    tags=["Quiz"],
)


QUESTION_COUNTS = {
    "4-6": 4,
    "7-8": 6,
    "9-10": 10,
}

PASS_PERCENTAGE = 0.60


class QuizStartRequest(BaseModel):
    child_profile_id: UUID
    state_name: str = Field(min_length=1, max_length=50)


class QuizSubmitRequest(BaseModel):
    attempt_id: UUID
    answers: dict[str, str]


def get_owned_profile(
    child_profile_id: UUID,
    parent_id: UUID,
    db: Session,
) -> ChildProfile:
    profile = db.scalar(
        select(ChildProfile).where(
            ChildProfile.id == child_profile_id,
            ChildProfile.parent_id == parent_id,
        )
    )

    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Child profile not found.",
        )

    return profile


def select_questions(state_name: str, count: int) -> list[dict]:
    question_bank = QUIZ_QUESTIONS.get(state_name)

    if not question_bank:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz questions are not available for this state.",
        )

    # Group questions by discovery category.
    categories: dict[str, list[dict]] = {}

    for question in question_bank:
        categories.setdefault(question["category"], []).append(question)

    available_count = sum(len(items) for items in categories.values())

    if available_count < count:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"This quiz needs {count} unique questions, but only "
                f"{available_count} are currently available for {state_name}. "
                "The question bank needs more questions."
            ),
        )

    for items in categories.values():
        random.shuffle(items)

    category_names = list(categories.keys())
    random.shuffle(category_names)

    selected = []

    # Select questions in rounds so categories are distributed.
    while len(selected) < count:
        added_this_round = False

        for category in category_names:
            if categories[category]:
                selected.append(categories[category].pop())
                added_this_round = True

                if len(selected) == count:
                    break

        if not added_this_round:
            break

    random.shuffle(selected)
    return selected


def public_question(question: dict) -> dict:
    # Never send correct_answer to the mobile app.
    return {
        "id": question["id"],
        "category": question["category"],
        "question": question["question"],
        "options": question["options"],
    }


@router.post("/start")
def start_quiz(
    payload: QuizStartRequest,
    db: Session = Depends(get_db),
    current_parent=Depends(get_current_parent),
):
    state_name = payload.state_name.strip()

    if state_name not in QUIZ_QUESTIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This state is not currently playable.",
        )

    profile = get_owned_profile(
        payload.child_profile_id,
        current_parent.id,
        db,
    )

    question_count = QUESTION_COUNTS.get(profile.age_band)

    if not question_count:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The child's age band is not supported.",
        )

    selected_questions = select_questions(
        state_name,
        question_count,
    )

    attempt = QuizAttempt(
        child_profile_id=profile.id,
        state_name=state_name,
        age_band=profile.age_band,
        question_ids=[question["id"] for question in selected_questions],
        total_questions=question_count,
    )

    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    return {
        "attempt_id": str(attempt.id),
        "child_profile_id": str(profile.id),
        "state_name": state_name,
        "age_band": profile.age_band,
        "total_questions": question_count,
        "questions": [
            public_question(question)
            for question in selected_questions
        ],
    }


@router.post("/submit")
def submit_quiz(
    payload: QuizSubmitRequest,
    db: Session = Depends(get_db),
    current_parent=Depends(get_current_parent),
):
    attempt = db.scalar(
        select(QuizAttempt)
        .join(
            ChildProfile,
            QuizAttempt.child_profile_id == ChildProfile.id,
        )
        .where(
            QuizAttempt.id == payload.attempt_id,
            ChildProfile.parent_id == current_parent.id,
        )
    )

    if not attempt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz attempt not found.",
        )

    if attempt.completed_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This quiz attempt has already been submitted.",
        )

    question_bank = QUIZ_QUESTIONS.get(attempt.state_name, [])
    question_lookup = {
        question["id"]: question
        for question in question_bank
    }

    expected_ids = set(attempt.question_ids)
    submitted_ids = set(payload.answers.keys())

    if submitted_ids != expected_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please submit an answer for every quiz question.",
        )

    score = 0

    for question_id, answer in payload.answers.items():
        question = question_lookup.get(question_id)

        if not question:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="An invalid question was submitted.",
            )

        if answer not in question["options"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="One or more submitted answers are invalid.",
            )

        if answer == question["correct_answer"]:
            score += 1

    total_questions = attempt.total_questions
    required_score = math.ceil(total_questions * PASS_PERCENTAGE)
    passed = score >= required_score

    attempt.score = score
    attempt.passed = passed
    attempt.completed_at = datetime.now(timezone.utc)

    stamp_awarded = False
    message = "Keep exploring and try again!"

    if passed:
        existing_stamp = db.scalar(
            select(PassportStamp).where(
                PassportStamp.child_profile_id == attempt.child_profile_id,
                PassportStamp.state_name == attempt.state_name,
            )
        )

        if existing_stamp is None:
            stamp = PassportStamp(
                child_profile_id=attempt.child_profile_id,
                state_name=attempt.state_name,
                score=score,
                total_questions=total_questions,
            )
            db.add(stamp)
            stamp_awarded = True
            message = "Wonderful! You earned a passport stamp!"
        else:
            # Keep the best score if the child improves on a retake.
            old_percentage = (
                existing_stamp.score / existing_stamp.total_questions
            )
            new_percentage = score / total_questions

            if new_percentage > old_percentage:
                existing_stamp.score = score
                existing_stamp.total_questions = total_questions

            message = "Amazing! You already have this state's passport stamp."

    db.commit()

    return {
        "state_name": attempt.state_name,
        "score": score,
        "total_questions": total_questions,
        "required_score": required_score,
        "passed": passed,
        "stamp_awarded": stamp_awarded,
        "message": message,
    }


@router.get("/passport/{child_profile_id}")
def get_passport(
    child_profile_id: UUID,
    db: Session = Depends(get_db),
    current_parent=Depends(get_current_parent),
):
    profile = get_owned_profile(
        child_profile_id,
        current_parent.id,
        db,
    )

    stamps = db.scalars(
        select(PassportStamp)
        .where(PassportStamp.child_profile_id == profile.id)
        .order_by(PassportStamp.awarded_at)
    ).all()

    return {
        "child_profile_id": str(profile.id),
        "stamps": [
            {
                "id": str(stamp.id),
                "state_name": stamp.state_name,
                "score": stamp.score,
                "total_questions": stamp.total_questions,
                "awarded_at": stamp.awarded_at,
            }
            for stamp in stamps
        ],
    }
