from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.deps import require_api_key
from app.api.routes import (
    calendar,
    commitments,
    graph,
    health,
    meetings,
    oauth,
    rag,
    speakers,
    team,
)
from app.config import settings


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_dirs()
    yield


app = FastAPI(title="Meeting Accountability Engine", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api/v1")
app.include_router(meetings.router, prefix="/api/v1", dependencies=[Depends(require_api_key)])
app.include_router(speakers.router, prefix="/api/v1", dependencies=[Depends(require_api_key)])
app.include_router(graph.router, prefix="/api/v1", dependencies=[Depends(require_api_key)])
app.include_router(commitments.router, prefix="/api/v1", dependencies=[Depends(require_api_key)])
app.include_router(calendar.router, prefix="/api/v1", dependencies=[Depends(require_api_key)])
app.include_router(oauth.router, prefix="/api/v1")
app.include_router(rag.router, prefix="/api/v1", dependencies=[Depends(require_api_key)])
app.include_router(team.router, prefix="/api/v1", dependencies=[Depends(require_api_key)])
