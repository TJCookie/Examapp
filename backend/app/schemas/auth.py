"""认证相关 Pydantic 请求/响应模型。"""

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    username: str = Field(min_length=2, max_length=50, examples=["zhangsan"])
    password: str = Field(
        min_length=6,
        max_length=100,
        examples=["abc123"],
        description="密码最少 6 位，必须包含字母和数字",
    )


class LoginRequest(BaseModel):
    username: str = Field(examples=["zhangsan"])
    password: str = Field(examples=["abc123"])


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserInfoResponse(BaseModel):
    id: int
    username: str
