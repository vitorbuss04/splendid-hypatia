from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from backend import models, schemas
from backend.ai_service import (
    AIImageError,
    MAX_IMAGE_BYTES,
    analyze_slicer_plate_image,
)
from backend.auth import get_current_user
from backend.config import get_gemini_model, get_server_gemini_api_key
from backend.routes.auth_routes import mask_api_key

router = APIRouter(prefix="/api/ai", tags=["IA"])


@router.get("/status", response_model=schemas.AIStatusResponse)
def get_ai_status(current_user: models.User = Depends(get_current_user)):
    raw_user_key = (getattr(current_user, "gemini_api_key", None) or "").strip()
    has_user_key = bool(raw_user_key)
    server_configured = bool(get_server_gemini_api_key())
    return schemas.AIStatusResponse(
        ai_available=has_user_key or server_configured,
        has_user_key=has_user_key,
        server_gemini_configured=server_configured,
        gemini_api_key_masked=mask_api_key(raw_user_key),
        model=get_gemini_model(),
    )


@router.post("/parse-plate-image", response_model=schemas.ParsePlateImageResponse)
async def parse_plate_image(
    image: UploadFile = File(...),
    current_user: models.User = Depends(get_current_user),
):
    raw_bytes = await image.read(MAX_IMAGE_BYTES + 1)
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=400,
            detail="A imagem excede o limite máximo de 10 MB.",
        )

    try:
        return await run_in_threadpool(
            analyze_slicer_plate_image,
            raw_bytes,
            image.content_type,
            getattr(current_user, "gemini_api_key", None),
        )
    except AIImageError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
