"""Health check endpoint."""

from fastapi import APIRouter

from app.detection.injection.monitor import mode

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    return {"status": "ok", "service": "agentshield", "injection_classifier": mode()}
