import asyncio
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
import hashlib
import jwt
import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.config import settings
from app.core.database import get_db
from app.models.base import User

security_scheme = HTTPBearer()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def is_legacy_md5(hashed: str) -> bool:
    return len(hashed) == 32 and all(c in "0123456789abcdef" for c in hashed.lower())


def verify_password(password: str, hashed: str) -> bool:
    if not hashed:
        return False
    if is_legacy_md5(hashed):
        return hashlib.md5(password.encode()).hexdigest() == hashed
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except (ValueError, TypeError):
        return False


async def hash_password_async(password: str) -> str:
    """在线程池里算 bcrypt。

    bcrypt 是同步的 CPU 操作（单次数百毫秒）。直接 `await` 不存在的同步调用会把
    事件循环堵死——实测 20 个并发注册耗时 12.8s，几乎等于逐个串行。
    bcrypt 是 C 扩展、计算时会释放 GIL，所以丢到线程池能真正并行。
    """
    return await asyncio.to_thread(hash_password, password)


async def verify_password_async(password: str, hashed: str) -> bool:
    return await asyncio.to_thread(verify_password, password, hashed)


def create_access_token(user_id: int, role: str = "student", token_version: int = 0) -> str:
    """签发 JWT。

    `token_version` 是会话版本号：库里 users.token_version 一变，这个 token
    立刻失效。没有它的话 JWT 只能等自然过期——改密码、踢人下线都做不到。
    """
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "tv": int(token_version or 0),
        "exp": now + timedelta(hours=settings.ACCESS_TOKEN_EXPIRE_HOURS),
        "iat": now,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def decode_token_full(token: str) -> Tuple[int, str, int]:
    """解出 (user_id, role, token_version)。只验签 + 验过期，**不查库**。"""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
        return int(payload["sub"]), payload.get("role", "student"), int(payload.get("tv") or 0)
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效或过期的认证令牌",
            headers={"WWW-Authenticate": "Bearer"},
        )


def decode_token(token: str) -> Tuple[int, str]:
    """兼容旧调用方：只取 (user_id, role)。需要校验会话时用 decode_token_full。"""
    user_id, role, _ = decode_token_full(token)
    return user_id, role


def _session_revoked() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="登录已失效，请重新登录",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def assert_session_alive(db: AsyncSession, user_id: int, token_version: int) -> None:
    """比对库里的 token_version；不一致说明会话已被吊销。"""
    row = await db.execute(select(User.token_version).where(User.id == user_id))
    current = row.scalar_one_or_none()
    if current is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
    if int(current or 0) != int(token_version or 0):
        raise _session_revoked()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    user_id, _, tv = decode_token_full(credentials.credentials)
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
    if int(user.token_version or 0) != int(tv or 0):
        raise _session_revoked()
    return user


async def get_current_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
    db: AsyncSession = Depends(get_db),
) -> int:
    user_id, _, tv = decode_token_full(credentials.credentials)
    await assert_session_alive(db, user_id, tv)
    return user_id


# 可选登录：排行榜这类「公开可看、登录后更准」的接口用它 ——
# 没带 token 时返回 0 而不是抛 401，游客也能看到全站排名。
optional_security_scheme = HTTPBearer(auto_error=False)


async def get_optional_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_security_scheme),
    db: AsyncSession = Depends(get_db),
) -> int:
    if credentials is None or not credentials.credentials:
        return 0
    try:
        user_id, _, tv = decode_token_full(credentials.credentials)
        await assert_session_alive(db, user_id, tv)
        return user_id
    except HTTPException:
        return 0  # 游客视角：token 坏了也当没登录，不报错