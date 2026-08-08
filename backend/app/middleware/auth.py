"""JWT 认证中间件。

从 Authorization 头提取 Bearer Token，解码后将 user_id 注入请求上下文。
"""

from fastapi import Request, HTTPException, status

from app.utils.security import decode_access_token


async def get_current_user_id(request: Request) -> int:
    """认证依赖：从 Authorization 头中提取并验证 JWT Token。

    验证通过后返回 user_id（int），失败抛出 401。

    用法：
        @router.get("/me")
        async def get_me(user_id: int = Depends(get_current_user_id)):
            ...
    """
    auth_header = request.headers.get("Authorization", "")
    token: str | None = None

    if auth_header.startswith("Bearer "):
        token = auth_header[7:]

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少认证令牌",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="令牌无效或已过期，请重新登录",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="令牌格式无效",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user_id
