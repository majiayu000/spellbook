"""The scaffold must retain the application error contract for structured context."""

from datetime import datetime, timezone
from uuid import UUID

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response

from myapp.api.middleware import setup_exception_handlers
from myapp.core.exceptions import AppError, NotFoundError


async def response_for(error: AppError) -> Response:
    # A standalone in-process ASGI app; no network service or global user state.
    app = FastAPI()
    setup_exception_handlers(app)

    @app.get("/failure")
    async def failure() -> None:
        raise error

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        return await client.get("/failure")


@pytest.mark.asyncio
async def test_error_context_cannot_override_authoritative_message_or_code() -> None:
    response = await response_for(AppError(
        message="The requested operation conflicts.",
        code="CONFLICT",
        status_code=409,
        context={"message": "unrelated detail", "code": "OTHER", "resource": "widget"},
    ))

    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "message": "The requested operation conflicts.",
            "code": "CONFLICT",
            "resource": "widget",
        }
    }


@pytest.mark.asyncio
async def test_typed_context_is_encoded_without_losing_the_intended_status() -> None:
    identifier = UUID("00000000-0000-0000-0000-000000000001")
    observed = datetime(2026, 1, 1, tzinfo=timezone.utc)
    response = await response_for(AppError(
        message="The requested operation conflicts.",
        code="CONFLICT",
        status_code=409,
        context={"resource_id": identifier, "observed_at": observed},
    ))

    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "message": "The requested operation conflicts.",
            "code": "CONFLICT",
            "resource_id": str(identifier),
            "observed_at": observed.isoformat(),
        }
    }


@pytest.mark.asyncio
async def test_existing_not_found_error_shape_is_unchanged() -> None:
    response = await response_for(NotFoundError("widget", "sample"))

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "message": "widget not found: sample",
            "code": "NOT_FOUND",
            "resource": "widget",
            "id": "sample",
        }
    }
