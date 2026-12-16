from fastapi import APIRouter

from config import settings

router = APIRouter(tags=["root"])


@router.get("/")
def read_root():
    return {"name": settings.APP_NAME, "version": settings.APP_VERSION, "docs": "/docs"}
