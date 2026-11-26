"""Australian dynamic utility tariff lookup endpoints (all 8 states and territories)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.schemas.solar import ApiResponse
from app.schemas.tariff import AuStateCode, AuTariffLookupData, CustomerType, TariffPlanDetail
from app.services.au_tariff_service import get_au_plan_detail, lookup_au_tariffs

router = APIRouter(prefix="/v1/tariffs/au", tags=["tariffs"])


@router.get("/lookup", response_model=ApiResponse[AuTariffLookupData])
async def lookup_australian_tariffs(
    state: Annotated[
        str | None,
        Query(
            description=(
                "Australian state/territory code or name "
                "(NSW, VIC, QLD, SA, WA, TAS, ACT, NT)"
            )
        ),
    ] = None,
    postcode: Annotated[
        str | None,
        Query(min_length=4, max_length=4, description="4-digit Australian postcode"),
    ] = None,
    city: Annotated[
        str | None,
        Query(description="Australian city, suburb, or regional town name"),
    ] = None,
    lat: Annotated[float | None, Query(ge=-45.0, le=-8.0)] = None,
    lon: Annotated[float | None, Query(ge=110.0, le=156.0)] = None,
    customer_type: Annotated[CustomerType, Query()] = "RESIDENTIAL",
    limit: Annotated[int, Query(ge=1, le=25)] = 12,
) -> ApiResponse[AuTariffLookupData]:
    """Lookup live retail or regulated electricity tariffs for any Australian location."""
    try:
        data = await lookup_au_tariffs(
            state=state,
            postcode=postcode,
            city=city,
            lat=lat,
            lon=lon,
            customer_type=customer_type,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "TARIFF_LOOKUP_INVALID", "message": str(exc)},
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "TARIFF_UPSTREAM_ERROR",
                "message": str(exc) or type(exc).__name__,
            },
        ) from exc

    return ApiResponse(
        success=True,
        data=data,
        meta={"cache_status": data.cache_status, "state": data.state},
    )


@router.get("/plans/{brand}/{plan_id}", response_model=ApiResponse[TariffPlanDetail])
async def get_australian_tariff_plan_detail(
    brand: str,
    plan_id: str,
    state: Annotated[AuStateCode | None, Query()] = None,
) -> ApiResponse[TariffPlanDetail]:
    """Retrieve detailed rate periods and solar feed-in tiers for a specific AU plan."""
    try:
        detail = await get_au_plan_detail(brand=brand, plan_id=plan_id, state=state)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TARIFF_PLAN_NOT_FOUND", "message": str(exc)},
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "TARIFF_UPSTREAM_ERROR",
                "message": str(exc) or type(exc).__name__,
            },
        ) from exc

    return ApiResponse(success=True, data=detail)
