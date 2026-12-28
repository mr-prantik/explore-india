
from fastapi import FastAPI
from app.database import test_database_connection

app = FastAPI(
    title="Explore India API",
    description="Backend API for the Explore India educational adventure app.",
    version="1.0.0",
)


@app.on_event("startup")
def startup_event():
    test_database_connection()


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
        "database": "configured",
    }
