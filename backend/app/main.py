
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import test_database_connection

from app.models import (
    Parent,
    ChildProfile,
    EmailVerificationToken,
    PassportStamp,
    QuizAttempt,
    Destination,
    LearningCategory,
)

from app.routers.auth import router as auth_router
from app.routers.child_profiles import router as child_profiles_router
from app.routers.quiz import router as quiz_router
from app.routers.knowledge import router as knowledge_router

from app.routers.admin_knowledge_facts import (
    router as admin_knowledge_facts_router,
)

from app.routers.admin_storybooks import (
    router as admin_storybooks_router,
)

@asynccontextmanager
async def lifespan(app: FastAPI):

    test_database_connection()

    print("Explore India database connection ready!")

    yield


app = FastAPI(
    title="Explore India API",
    description=(
        "Backend API for the Explore India "
        "educational adventure app."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


app.include_router(auth_router)

app.include_router(child_profiles_router)

app.include_router(quiz_router)

app.include_router(knowledge_router)

app.include_router(admin_knowledge_facts_router)

app.include_router(
    admin_storybooks_router
)


@app.get("/")
def root():

    return {
        "message": "Welcome to Explore India API",
        "status": "running",
    }


@app.get("/health")
def health_check():

    return {
        "status": "healthy",
        "database": "connected",
    }
