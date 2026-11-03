"""M1: HTTP API foundation. No device control is implemented yet."""

from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

from server import __version__


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    time_utc: datetime


app = FastAPI(
    title="MMT - Parental Control",
    description="M1: server HTTP nền tảng cho đồ án Mạng máy tính.",
    version=__version__,
)


@app.get("/", tags=["System"])
def index() -> dict[str, str]:
    return {
        "project": "MMT - Parental Control",
        "milestone": "M1 - HTTP API foundation",
        "version": __version__,
        "health_url": "/health",
        "docs_url": "/docs",
    }


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="mmt-server",
        version=__version__,
        time_utc=datetime.now(timezone.utc),
    )
