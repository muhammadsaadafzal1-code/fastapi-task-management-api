"""FastAPI application entry point.

Run locally with:
    uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs for interactive OpenAPI documentation.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import init_db
from app.routers import auth, projects, tasks


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Task Management API",
    description=(
        "A per-user task management REST API built with FastAPI, SQLAlchemy, "
        "and Pydantic. Users register and log in to receive a JWT bearer "
        "token, then manage their own projects and tasks with priorities, "
        "due dates, statuses, filtering, search, and pagination. "
        "Users can only ever see or modify their own data."
    ),
    version="1.0.0",
    contact={
        "name": "Muhammad Saad Afzal",
        "url": "https://github.com/muhammadsaadafzal1-code",
    },
    license_info={"name": "MIT"},
    lifespan=lifespan,
)

# Permissive CORS for local development / portfolio demos. Restrict
# allow_origins to your frontend's origin in a real deployment.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(tasks.router)


@app.get("/", tags=["meta"], summary="API information")
def root() -> dict:
    return {
        "name": "Task Management API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health", tags=["meta"], summary="Health check")
def health() -> dict:
    return {"status": "ok"}
