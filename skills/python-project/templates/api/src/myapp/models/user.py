"""User models."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from pydantic.json_schema import SkipJsonSchema


class UserBase(BaseModel):
    email: EmailStr
    name: str = Field(min_length=2, max_length=100)


class UserCreate(UserBase):
    """Request model for creating a user."""

    pass


class UserUpdate(BaseModel):
    """Request model for updating a user."""

    email: EmailStr | SkipJsonSchema[None] = Field(default_factory=lambda: None)
    name: Annotated[str, Field(min_length=2, max_length=100)] | SkipJsonSchema[None] = Field(
        default_factory=lambda: None
    )

    @field_validator("email", "name")
    @classmethod
    def reject_explicit_null(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("omit the field to leave it unchanged")
        return value


class User(UserBase):
    """Response model for user."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime
