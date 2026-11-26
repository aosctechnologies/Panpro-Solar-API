"""FastAPI application entrypoint."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.core.config import get_settings
from app.schemas.solar import ApiError, ApiResponse

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description=(
        "Geospatial Solar Analysis API: Building/Tree Heights, 3D Reconstruction, "
        "Roof Slope/Azimuth, Shadow Simulation, Usable Area & Panel Placement."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    """Normalize HTTPException into the standard ApiResponse envelope."""
    detail = exc.detail
    if isinstance(detail, dict):
        err = ApiError(
            code=str(detail.get("code", "HTTP_ERROR")),
            message=str(detail.get("message", "Request failed")),
        )
    else:
        err = ApiError(code="HTTP_ERROR", message=str(detail))

    payload = ApiResponse[None](success=False, data=None, error=err)
    return JSONResponse(status_code=exc.status_code, content=payload.model_dump())


app.include_router(router)
