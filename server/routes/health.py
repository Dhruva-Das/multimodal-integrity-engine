import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(request: Request):
    """Healthy means batches can run: the job database answers and the runner is alive."""
    problems = []
    try:
        request.app.state.job_store.ping()
    except Exception:
        logger.exception("job database check failed")
        problems.append("job database unavailable")
    if not request.app.state.job_runner.is_alive():
        problems.append("batch runner stopped")
    if problems:
        return JSONResponse(
            status_code=503,
            content={
                "status": "ERROR",
                "statusCode": 503,
                "message": "; ".join(problems),
                "data": {"status": "unhealthy"},
            },
        )
    return {"status": "SUCCESS", "statusCode": 200, "message": "OK", "data": {"status": "healthy"}}
