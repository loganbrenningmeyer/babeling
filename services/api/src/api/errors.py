"""Return safe failure identifiers without recording request bodies or exception text."""
import logging
from uuid import uuid4

from fastapi.responses import JSONResponse


def safe_error(operation: str, exc: Exception) -> dict[str, str]:
    request_id = uuid4().hex
    logging.getLogger(__name__).error(
        "operation=%s failure=%s request_id=%s",
        operation, type(exc.__cause__ or exc.__context__ or exc).__name__, request_id,
    )
    return {"error": "Request failed", "requestId": request_id}


def error_response(operation: str, exc: Exception, status: int = 500) -> JSONResponse:
    data = safe_error(operation, exc)
    return JSONResponse(
        status_code=status,
        content={**data, "detail": data["error"]},
        headers={"X-Request-Id": data["requestId"], "Cache-Control": "no-store"},
    )
