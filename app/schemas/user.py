import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class WeChatLoginRequest(BaseModel):
    code: str = Field(..., description="WeChat wx.login() code")


class DevLoginRequest(BaseModel):
    username: str = Field(..., description="Test username for dev login")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: uuid.UUID
    wx_openid: str
    wx_unionid: str | None = None
    nickname: str | None = None
    avatar_url: str | None = None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProfileData(BaseModel):
    gender: str | None = None
    age: int | None = None
    height_cm: float | None = None
    weight_kg: float | None = None
    goal: str | None = None
    activity_level: str | None = None
    allergies: dict[str, Any] | None = None
    preferences: dict[str, Any] | None = None


class ProfileUpdateRequest(BaseModel):
    gender: str | None = None
    age: int | None = None
    height_cm: float | None = None
    weight_kg: float | None = None
    goal: str | None = None
    activity_level: str | None = None
    allergies: dict[str, Any] | None = None
    preferences: dict[str, Any] | None = None


class UserProfileResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    gender: str | None = None
    age: int | None = None
    height_cm: float | None = None
    weight_kg: float | None = None
    goal: str | None = None
    activity_level: str | None = None
    allergies: dict[str, Any] | None = None
    preferences: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class UserWithProfileResponse(BaseModel):
    id: uuid.UUID
    wx_openid: str
    wx_unionid: str | None = None
    nickname: str | None = None
    avatar_url: str | None = None
    status: str
    profile: ProfileData | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
