from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from app.core.database import get_db
from app.core.security import (
    hash_password,
    verify_password,
    hash_password_async,
    verify_password_async,
    is_legacy_md5,
    create_access_token,
    get_current_user,
)
from app.core.deps import CurrentUser, current_user
from app.models.base import User

router = APIRouter()


class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str
    password: str
    name: str
    # 安全：不接收客户端传入的 role。此处曾有一个 `role: str = "student"` 字段，
    # 客户端只要发 {"role": "teacher"} 就能注册成教师，进而拿到整个学科包编辑后台。
    # 教师账号必须由管理员创建或走邀请码，自助注册一律是学生。


class PasswordChangeRequest(BaseModel):
    old_password: str
    new_password: str


class AuthResponse(BaseModel):
    success: bool
    user_id: int = 0
    name: str = ""
    username: str = ""
    role: str = "student"
    token: str = ""
    error: str = ""


@router.post("/login", response_model=AuthResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.username == req.username))
    user = result.scalar_one_or_none()
    if not user:
        return AuthResponse(success=False, error="用户名不存在")
    if not await verify_password_async(req.password, user.password_hash):
        return AuthResponse(success=False, error="密码错误")
    if is_legacy_md5(user.password_hash):
        user.password_hash = await hash_password_async(req.password)
        await db.commit()
    token = create_access_token(user.id, user.role or "student", user.token_version or 0)
    return AuthResponse(
        success=True,
        user_id=user.id,
        name=user.name,
        username=user.username or "",
        role=user.role or "student",
        token=token,
    )


@router.post("/register", response_model=AuthResponse)
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(User).where(User.username == req.username))
    if existing.scalar_one_or_none():
        return AuthResponse(success=False, error="用户名已存在")

    user = User(
        username=req.username,
        name=req.name,
        password_hash=await hash_password_async(req.password),
        direction="数据库开发",
        role="student",  # 固定值：自助注册不产生教师/管理员
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(user.id, user.role or "student", user.token_version or 0)
    return AuthResponse(
        success=True,
        user_id=user.id,
        name=user.name,
        username=user.username,
        role=user.role or "student",
        token=token,
    )


@router.get("/me")
async def get_me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "username": current_user.username,
        "name": current_user.name,
        "role": current_user.role or "student",
        "class_name": current_user.class_name,
        "direction": current_user.direction,
        "progress": current_user.progress,
        "stars": current_user.stars,
        "total_study_time": current_user.total_study_time,
        "consecutive_days": current_user.consecutive_days,
    }


@router.post("/password", summary="修改自己的密码（旧密码校验 + 旧会话失效）")
async def change_password(
    req: PasswordChangeRequest,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """学生自助改密。

    为什么不让前端只发新密码：学号是公开信息（名单里就有），
    只凭登录态就能改密等于任何碰到别人手机的人都能接管账号，
    所以必须校验旧密码。改完 token_version +1 —— 其他设备上的旧 token
    立刻失效，只把本次调用换到新 token 上，用户不会被自己踢下线。
    """
    old_pwd = (req.old_password or "").strip()
    new_pwd = (req.new_password or "").strip()
    if not old_pwd or not new_pwd:
        raise HTTPException(status_code=400, detail="请填写当前密码与新密码")
    if len(new_pwd) < 6:
        raise HTTPException(status_code=400, detail="新密码至少 6 位")
    if len(new_pwd) > 72:
        # bcrypt 只认前 72 字节，超长会被静默截断，不如直接拒绝
        raise HTTPException(status_code=400, detail="新密码最多 72 位")
    if new_pwd == old_pwd:
        raise HTTPException(status_code=400, detail="新密码不能与当前密码相同")

    user = (await db.execute(select(User).where(User.id == me.id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail="用户不存在")
    if not await verify_password_async(old_pwd, user.password_hash):
        raise HTTPException(status_code=400, detail="当前密码不正确")

    user.password_hash = await hash_password_async(new_pwd)
    user.token_version = (user.token_version or 0) + 1
    await db.commit()

    token = create_access_token(user.id, user.role or "student", user.token_version or 0)
    return {"ok": True, "token": token}
