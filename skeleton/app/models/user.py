"""사용자 모델 (ARCHITECTURE.md §8).

자체 계정 인증용 users 테이블. role 로 일반/관리자를 구분한다.
회원가입(§9)으로 만든 계정은 email 을 갖고, 시드·CLI 로 만든 관리자는 email 이 없을 수 있다.
"""
import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import now
from app.db.base import Base


class UserRole(enum.StrEnum):
    """사용자 권한 (StrEnum — DB 에는 값 문자열로 저장. ruff UP042: py3.11+ 는 str+Enum 대신 StrEnum)."""

    USER = "user"
    ADMIN = "admin"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    # 가입 때 받는 이메일(소문자 정규화, 인증하지 않는다). 시드·CLI 계정은 NULL 일 수 있다 —
    # unique 인덱스는 NULL 을 여러 개 허용한다(PostgreSQL·SQLite 공통).
    email: Mapped[str | None] = mapped_column(String(254), unique=True, index=True, nullable=True)
    # NULL = 비밀번호 없는 계정. SSO 로만 로그인하는 계정을 받을 자리다(§9 "SSO 도입 시 확장").
    # 비밀번호 로그인은 NULL 계정을 항상 거부한다(user_service.authenticate).
    hashed_password: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(
        String(20), default=UserRole.USER.value, server_default=UserRole.USER.value
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # server_default: ORM 외 경로(psql 수동 INSERT, ETL)의 NOT NULL 위반 방지.
    # DB 세션 timezone 이 Asia/Seoul 이므로(engine.py) DB-side now() 도 KST 기준이다.
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now, server_default=func.now())

    @property
    def is_admin(self) -> bool:
        return self.role == UserRole.ADMIN.value
