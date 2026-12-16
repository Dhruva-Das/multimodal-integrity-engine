from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check():
    return {"status": "SUCCESS", "statusCode": 200, "message": "OK", "data": {"status": "healthy"}}
