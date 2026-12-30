"""Shared test fixtures."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from myapp.api.deps import get_user_service
from myapp.main import app
from myapp.services.user import UserService


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """Async test client with a fresh in-memory service for each test."""
    service = UserService()
    previous_override = app.dependency_overrides.get(get_user_service)
    app.dependency_overrides[get_user_service] = lambda: service
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            yield client
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_user_service, None)
        else:
            app.dependency_overrides[get_user_service] = previous_override


@pytest.fixture
def user_data() -> dict[str, str]:
    """Sample user data for tests."""
    return {
        "email": "test@example.com",
        "name": "Test User",
    }
