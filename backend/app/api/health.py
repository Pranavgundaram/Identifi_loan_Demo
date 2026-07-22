from fastapi import APIRouter

router = APIRouter()


@router.get("/api/health")
async def healthz() -> dict:
    return {"status": "ok"}
