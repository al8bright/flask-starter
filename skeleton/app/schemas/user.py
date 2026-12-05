"""사용자/인증 스키마 (ARCHITECTURE.md §8) — Pydantic v2."""
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.sanitize import has_unsafe_text_chars

# 상한의 SSOT 는 해시 생성 지점(core.security)이다. 여기서는 같은 불변식을 HTTP 입력에 미리 적용해
# 절단된 비밀번호가 동일 판정되는 착시를 막고 422 로 거부한다.
from app.core.security import BCRYPT_MAX_PASSWORD_BYTES, validate_new_password

# 가입 아이디 — 영문 소문자·숫자로 시작하고 영문 소문자·숫자·`_`·`-`·`.` 만, 4~30자.
# 대문자를 받지 않는 이유: 아이디 비교는 대소문자를 구분하므로 `Admin`·`admin` 같은 닮은꼴 계정이 생긴다.
# 로그인(LoginRequest)에는 걸지 않는다 — 시드·CLI 로 만든 기존 계정은 이 규칙 밖일 수 있다.
USERNAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{3,29}$")
# 이메일 — 형식의 엄밀한 검증이 아니라 명백한 오입력을 거르는 최소 규칙이다(인증 메일을 보내지 않는다).
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EMAIL_MAX_LENGTH = 254


def checked_new_password(v: str) -> str:
    """새 비밀번호 정책(core.security.validate_new_password)을 HTTP 입력에 적용한다 — 위반은 422."""
    validate_new_password(v)
    return v


def checked_new_username(v: str) -> str:
    """새로 만드는 계정의 아이디 규칙(USERNAME_PATTERN) — 회원가입·관리자 사용자 추가가 함께 쓴다."""
    if not USERNAME_PATTERN.fullmatch(v):
        raise ValueError("아이디는 영문 소문자·숫자로 시작하는 4~30자(영문 소문자·숫자·_·-·.)여야 합니다.")
    return v


def checked_email(v: str) -> str:
    """이메일 정규화(소문자)·최소 형식 검사 — 회원가입·관리자 사용자 추가가 함께 쓴다."""
    # 비교·중복 검사가 대소문자에 흔들리지 않게 소문자로 정규화해 저장한다.
    v = v.strip().lower()
    # 이메일도 관리자 화면에 그대로 실린다 — 양방향 재정렬 문자 등 서식 문자를 아이디와 같이 거부한다.
    if has_unsafe_text_chars(v) or not EMAIL_PATTERN.fullmatch(v):
        raise ValueError("이메일 형식이 올바르지 않습니다.")
    return v


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("username")
    @classmethod
    def username_without_control_chars(cls, v: str) -> str:
        # 아이디는 감사 로그·관리자 화면에 그대로 실린다 — 개행·양방향 재정렬 문자 등으로 로그 줄을 위조하거나
        # 다른 아이디처럼 보이게 하는 입력을 422 로 거부한다(로그 기록 자체도 %r 로 이스케이프한다).
        if has_unsafe_text_chars(v):
            raise ValueError("아이디에 제어 문자나 서식 문자를 쓸 수 없습니다.")
        return v

    @field_validator("password")
    @classmethod
    def password_within_bcrypt_limit(cls, v: str) -> str:
        if len(v.encode("utf-8")) > BCRYPT_MAX_PASSWORD_BYTES:
            raise ValueError(f"비밀번호는 UTF-8 기준 {BCRYPT_MAX_PASSWORD_BYTES} bytes 이하여야 합니다.")
        return v


class RegisterRequest(BaseModel):
    """회원가입 요청 (POST /auth/register)."""

    username: str = Field(min_length=4, max_length=30)
    email: str = Field(min_length=3, max_length=EMAIL_MAX_LENGTH)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("username")
    @classmethod
    def username_format(cls, v: str) -> str:
        return checked_new_username(v)

    @field_validator("email")
    @classmethod
    def email_format(cls, v: str) -> str:
        return checked_email(v)

    @field_validator("password")
    @classmethod
    def password_policy(cls, v: str) -> str:
        return checked_new_password(v)


class PasswordChangeRequest(BaseModel):
    """본인 비밀번호 변경 요청 (POST /auth/password)."""

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)

    @field_validator("new_password")
    @classmethod
    def new_password_policy(cls, v: str) -> str:
        return checked_new_password(v)


class TokenResponse(BaseModel):
    """로그인/리프레시/회원가입 공통 응답 — 토큰 쌍과 각각의 유효 초.

    expires_in/refresh_expires_in 은 절대 시각이 아니라 "지금부터 남은 초" 다
    — 클라이언트가 서버와 시계를 맞출 필요 없이 갱신 시점을 계산할 수 있게 한다.
    refresh_token 은 body 모드에서만 채워진다. cookie 모드에서는 httpOnly 쿠키로만 나가고
    본문에는 null 이다 — JS 가 refresh 토큰을 읽을 수 없어야 한다(§9).
    """

    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in: int
    refresh_expires_in: int


# refresh 토큰 형식은 "<sid>.<urlsafe 43자>" (core.security). 상한은 형식 SSOT 에 맞춘
# 엄밀값이 아니라 비정상 입력으로 SHA-256 를 대용량 문자열에 돌리지 않게 하는 방어선이다.
REFRESH_TOKEN_MAX_LENGTH = 128


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=REFRESH_TOKEN_MAX_LENGTH)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=REFRESH_TOKEN_MAX_LENGTH)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str | None
    role: str
    is_active: bool
