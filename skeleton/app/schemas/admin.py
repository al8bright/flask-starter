"""관리자 스키마 — 대시보드·사용자·세션·로그인 스로틀 (ARCHITECTURE.md §8)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.user import EMAIL_MAX_LENGTH, checked_email, checked_new_password, checked_new_username

# UserRole(models/user.py) 값과 같아야 한다.
RoleValue = Literal["user", "admin"]


class UserCounts(BaseModel):
    total: int
    active: int
    inactive: int


class NoticeCounts(BaseModel):
    published: int
    draft: int


class DashboardRead(BaseModel):
    users: UserCounts
    active_sessions: int
    locked_accounts: int
    notices: NoticeCounts
    active_banners: int
    db: Literal["ok", "error"]
    # 적용된 Alembic 리비전. alembic_version 테이블이 없으면(테스트 DB 등) None.
    alembic_revision: str | None


class AdminUserRead(BaseModel):
    id: int
    username: str
    email: str | None
    role: str
    is_active: bool
    created_at: datetime
    active_session_count: int


class AdminUserCreate(BaseModel):
    """관리자 사용자 추가 (POST /admin/users) — 회원가입을 닫은 사이트(fastpg-vite)의 계정 발급 경로.

    아이디·이메일·비밀번호 규칙은 회원가입(RegisterRequest)과 같다. 이메일은 선택이다(업무 계정은 없을 수 있다).
    """

    username: str = Field(min_length=4, max_length=30)
    password: str = Field(min_length=1, max_length=128)
    role: RoleValue = "user"
    email: str | None = Field(None, max_length=EMAIL_MAX_LENGTH)

    @field_validator("username")
    @classmethod
    def username_format(cls, v: str) -> str:
        return checked_new_username(v)

    @field_validator("password")
    @classmethod
    def password_policy(cls, v: str) -> str:
        return checked_new_password(v)

    @field_validator("email")
    @classmethod
    def email_format(cls, v: str | None) -> str | None:
        # 빈 문자열은 "이메일 없음" 으로 본다 — 폼이 빈 칸을 그대로 보내도 422 가 되지 않게 한다.
        if v is None or not v.strip():
            return None
        return checked_email(v)


class AdminUserUpdate(BaseModel):
    """부분 수정 — 보낸 필드만 바꾼다."""

    role: RoleValue | None = None
    is_active: bool | None = None


class AdminSessionRead(BaseModel):
    id: int
    user_id: int
    username: str
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime


class RevokedCount(BaseModel):
    revoked: int


class LoginThrottleRead(BaseModel):
    username: str
    # 정규화한 접속 IP(IPv6 는 /64 네트워크, 알 수 없으면 "unknown"). None 이면 username 전체 합산 칸이다.
    client_ip: str | None
    failed_count: int
    locked_until: datetime | None
    last_failed_at: datetime
    is_locked: bool
