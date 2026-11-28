"""FastAPI application entrypoint."""

from __future__ import annotations

import os
import sys

# Ensure Windows C++ runtime DLLs are located for compiled C-extensions (pyclipper, rasterio)
if sys.platform == "win32":
    import ctypes
    from pathlib import Path

    _possible_dll_dirs = [
        Path(sys.prefix) / "Lib" / "site-packages" / "pyclipper",
        Path(sys.prefix) / "Scripts",
        Path(sys.prefix),
    ]
    for _d in _possible_dll_dirs:
        if _d.exists():
            try:
                os.add_dll_directory(str(_d))
                _dll_file = _d / "msvcp140.dll"
                if _dll_file.exists():
                    ctypes.CDLL(str(_dll_file))
            except Exception:
                pass

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from mangum import Mangum

from app.api.routes import router
from app.api.tariff_routes import router as tariff_router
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
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root_index() -> dict[str, str]:
    """Root discovery endpoint."""
    return {
        "service": settings.app_name,
        "version": "0.1.0",
        "status": "online",
        "docs": "/docs",
        "health": "/health",
        "api_prefix": "/v1/solar",
    }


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
app.include_router(tariff_router)

# AWS Lambda ASGI handler
handler = Mangum(app, lifespan="off")
