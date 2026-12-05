"""인증 세션(refresh 토큰) 서비스 (ARCHITECTURE.md §8, §9) — 비즈니스 로직.

refresh 토큰 1개 = auth_sessions 행 1개. 평문은 저장하지 않고 SHA-256 hex 만 저장하며,
비교는 hmac.compare_digest(상수시간)로 한다. 세션 행이 살아 있어야(sid) access 토큰도
유효하므로(dependencies.get_current_user), revoke 는 즉시 무효화 수단이다.
"""
import hmac
import logging
from datetime import timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import (
    derive_next_refresh_token,
    hash_refresh_token,
    new_refresh_token,
    now,
    parse_session_id,
)
from app.models.auth_session import AuthSession
from app.models.user import User
from app.services.exceptions import ServiceError

# 보안 이벤트(로그인/로그아웃/재사용 감지 등)는 일반 로그와 분리 수집할 수 있도록 전용 로거를 쓴다.
audit = logging.getLogger("app.audit")

# 실패 사유(형식 오류/미존재/만료/폐기/재사용)는 응답 메시지로 구분하지 않는다
# — 공격자가 토큰 상태를 탐침하지 못하게 하고, 원인 구분은 감사 로그로만 남긴다.
INVALID_REFRESH_MESSAGE = "유효하지 않은 토큰입니다."

# 정상 회전 직후 "이전 토큰"을 재사용할 수 있는 유예(초). access 만료 후 첫 페이지 열기에서
# 브라우저가 문서 요청 + prefetch 를 동시에 보내면 전부 같은 refresh 토큰으로 /auth/refresh 를
# 치는데, 유예가 없으면 경쟁에서 진 요청들이 "재사용 감지" 로 오판돼 정상 사용자가 세션째
# 로그아웃당한다. 60초는 동시 요청·재시도가 수습되기에 충분하면서 사람이 개입하는 공격
# 시나리오보다 짧은 값이다. 보안 트레이드오프: 유예 내 이전 토큰 재사용을 허용하지만, 그 토큰을
# 가진 공격자는 회전 전에도 같은 토큰을 쓸 수 있었으므로 실질적인 추가 노출은 없다.
ROTATION_GRACE_SECONDS = 60


def create_session(db: Session, *, user_id: int) -> tuple[AuthSession, str]:
    """로그인 시 세션 행을 만들고 (세션, refresh 평문)을 반환한다. 평문은 응답으로만 나간다."""
    settings = get_settings()
    session = AuthSession(
        user_id=user_id,
        # 토큰 형식이 "<session_id>.<secret>" 이라 id 가 나와야 진짜 해시를 계산할 수 있다.
        # NOT NULL 을 지키기 위해 임시 해시(버리는 무작위 값)로 INSERT(flush) 후
        # 실제 해시로 교체한다(동일 트랜잭션).
        refresh_token_hash=new_refresh_token(0)[1],
        expires_at=now() + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(session)
    db.flush()
    plain, hashed = new_refresh_token(session.id)
    session.refresh_token_hash = hashed
    db.commit()
    db.refresh(session)
    return session, plain


def _find_session(db: Session, refresh_token: str) -> AuthSession | None:
    """토큰의 sid 로 세션 행을 찾는다. 형식 오류/미존재면 None (해시 비교는 하지 않는다)."""
    session_id = parse_session_id(refresh_token)
    if session_id is None:
        return None
    return db.get(AuthSession, session_id)


def _hash_matches(stored_hash: str | None, refresh_token: str) -> bool:
    """저장 해시와 제출 토큰의 해시를 상수시간 비교한다. 저장 해시가 없으면(prev NULL) False."""
    if stored_hash is None:
        return False
    return hmac.compare_digest(stored_hash, hash_refresh_token(refresh_token))


def _within_rotation_grace(session: AuthSession) -> bool:
    """마지막 정상 회전 이후 유예(ROTATION_GRACE_SECONDS) 안인가."""
    if session.rotated_at is None:
        return False
    return (now() - session.rotated_at).total_seconds() <= ROTATION_GRACE_SECONDS


def is_expired(session: AuthSession) -> bool:
    return session.expires_at <= now()


def is_active_session(db: Session, session_id: int) -> bool:
    """sid 세션이 살아 있는가(존재·미폐기·미만료) — access 토큰의 요청별 즉시 무효화 검사."""
    session = db.get(AuthSession, session_id)
    return session is not None and session.revoked_at is None and not is_expired(session)


def rotate(db: Session, refresh_token: str) -> tuple[AuthSession, str]:
    """refresh 토큰을 검증하고 회전한다. 성공 시 (세션, 새 평문) 반환.

    - 형식 오류/미존재/폐기/만료 → ServiceError("invalid_refresh_token").
    - 새 토큰은 제출된 토큰에서 결정적으로 유도한다(security.derive_next_refresh_token).
      같은 토큰으로 동시에 들어온 요청은 모두 같은 새 토큰을 받는다 — 무작위로 만들면 경쟁에서
      진 요청의 토큰이 저장되지 않아 그 탭이 다음 refresh 에서 로그아웃된다.
    - current 해시 일치 → 정상 회전: prev ← 기존 current, current ← 새 해시, 유예 창(rotated_at)
      이 여기서만 열린다. 갱신은 "current 가 아직 제출 토큰일 때만" 바꾸는 비교 후 교체(CAS)다.
      동시 요청이 먼저 회전했으면 저장된 값이 곧 우리가 낼 값이므로 그대로 성공한다(lost update 없음).
    - prev 해시 일치 + 유예(ROTATION_GRACE_SECONDS) 안 → 동시 refresh 경쟁에서 늦게 도착한 요청이다.
      유도 결과가 현재 토큰과 같으므로 DB 상태(prev·rotated_at)는 바꾸지 않고 같은 토큰을 준다
      — 유예 창이 슬라이딩하면 탈취된 이전 토큰이 60초마다 갱신을 반복하며 무한히 살아남는다.
    - prev 해시 일치 + 유예 초과 = 이미 회전된 이전 토큰의 재사용 → 탈취 신호로 보고 세션을
      즉시 폐기한다. 이 토큰은 실제로 발급됐던 값이므로 "토큰 소지" 가 증명된 경우다.
    - 둘 다 불일치 → 401 만 내고 세션은 **폐기하지 않는다**. sid 는 토큰 앞부분의 평문(연번)이라
      무작위 secret 시도로 폐기하면 인증 없이 남의 세션을 끊을 수 있다(로그아웃 revoke 와 같은 원칙).
      감사 로그(warning)로만 남긴다.
    - expires_at 은 연장하지 않는다 — 로그인 시점 기준 절대 수명(REFRESH_TOKEN_EXPIRE_DAYS)을 유지한다.
    """
    session = _find_session(db, refresh_token)
    if session is None:
        raise ServiceError("invalid_refresh_token", INVALID_REFRESH_MESSAGE)
    if session.revoked_at is not None or is_expired(session):
        audit.info(
            "refresh 거부(폐기/만료): session_id=%s user_id=%s", session.id, session.user_id
        )
        raise ServiceError("invalid_refresh_token", INVALID_REFRESH_MESSAGE)
    current_ok = _hash_matches(session.refresh_token_hash, refresh_token)
    prev_ok = not current_ok and _hash_matches(session.prev_token_hash, refresh_token)
    grace_ok = prev_ok and _within_rotation_grace(session)
    if not current_ok and not grace_ok:
        if prev_ok:
            session.revoked_at = now()
            db.commit()
            audit.warning(
                "refresh 재사용 감지(탈취 신호) — 세션 폐기: session_id=%s user_id=%s",
                session.id,
                session.user_id,
            )
        else:
            audit.warning(
                "refresh 거부(해시 불일치 — 세션 유지): session_id=%s user_id=%s",
                session.id,
                session.user_id,
            )
        raise ServiceError("invalid_refresh_token", INVALID_REFRESH_MESSAGE)
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        # 비활성화된 계정의 세션은 더 굴리지 않는다 — 같은 401 로 응답해 상태를 드러내지 않는다.
        session.revoked_at = now()
        db.commit()
        audit.info(
            "refresh 거부(비활성 계정) — 세션 폐기: session_id=%s user_id=%s",
            session.id,
            session.user_id,
        )
        raise ServiceError("invalid_refresh_token", INVALID_REFRESH_MESSAGE)
    plain, hashed = derive_next_refresh_token(
        session.id, refresh_token, get_settings().secret_key
    )
    if current_ok:
        _rotate_current(db, session, presented_hash=session.refresh_token_hash, next_hash=hashed)
    else:
        _confirm_grace(db, session, next_hash=hashed)
    return session, plain


def _rotate_current(db: Session, session: AuthSession, *, presented_hash: str, next_hash: str) -> None:
    """정상 회전을 비교 후 교체(CAS)로 기록한다. 동시 요청이 먼저 같은 회전을 했으면 그 결과를 쓴다."""
    ts = now()
    result = db.execute(
        update(AuthSession)
        .where(
            AuthSession.id == session.id,
            AuthSession.refresh_token_hash == presented_hash,
            AuthSession.revoked_at.is_(None),
        )
        .values(
            prev_token_hash=presented_hash,
            refresh_token_hash=next_hash,
            rotated_at=ts,
            last_used_at=ts,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 1:
        db.commit()
        db.refresh(session)
        audit.info("refresh 회전: session_id=%s user_id=%s", session.id, session.user_id)
        return
    # 갱신된 행이 없다 = 읽은 뒤 다른 요청이 먼저 회전(또는 폐기)했다.
    db.rollback()
    db.refresh(session)
    if session.revoked_at is not None or not hmac.compare_digest(
        session.refresh_token_hash, next_hash
    ):
        audit.info(
            "refresh 거부(동시 갱신 충돌): session_id=%s user_id=%s", session.id, session.user_id
        )
        raise ServiceError("invalid_refresh_token", INVALID_REFRESH_MESSAGE)
    audit.info("refresh 회전(동시 요청 합류): session_id=%s user_id=%s", session.id, session.user_id)


def _confirm_grace(db: Session, session: AuthSession, *, next_hash: str) -> None:
    """유예 안 이전 토큰 — 유도한 토큰이 현재 토큰과 같을 때만 그대로 돌려준다(상태 불변)."""
    if not hmac.compare_digest(session.refresh_token_hash, next_hash):
        # current 가 이미 한 번 더 회전했다(이전 토큰은 두 세대 전) — 폐기하지 않고 거부한다.
        audit.info(
            "refresh 거부(유예 토큰 세대 불일치): session_id=%s user_id=%s",
            session.id,
            session.user_id,
        )
        raise ServiceError("invalid_refresh_token", INVALID_REFRESH_MESSAGE)
    session.last_used_at = now()
    db.commit()
    db.refresh(session)
    audit.info(
        "refresh 회전(동시 요청 유예): session_id=%s user_id=%s", session.id, session.user_id
    )


def revoke(db: Session, refresh_token: str) -> None:
    """로그아웃 — 토큰이 유효하면 세션을 폐기한다. 어떤 입력에도 예외 없이 멱등이다.

    해시가 일치할 때만 폐기한다 — sid 는 토큰에 노출된 평문이므로, 해시 검증 없이 폐기하면
    sid 만 아는 제3자가 남의 세션을 끊을 수 있다(토큰 "소지" 가 폐기 권한이다).
    prev 해시 일치도 허용한다 — 동시 refresh 경쟁에서 진 탭이 낡은 토큰을 들고 로그아웃해도
    성공해야 하고, 폐기는 파괴적 회전과 달리 넓게 받아도 안전이 강해질 뿐이다(유예 무관).
    """
    session = _find_session(db, refresh_token)
    if session is None or session.revoked_at is not None:
        return
    if not _hash_matches(session.refresh_token_hash, refresh_token) and not _hash_matches(
        session.prev_token_hash, refresh_token
    ):
        return
    session.revoked_at = now()
    db.commit()
    audit.info("로그아웃(세션 폐기): session_id=%s user_id=%s", session.id, session.user_id)


def refresh_expires_in_seconds(session: AuthSession) -> int:
    """세션 refresh 토큰의 남은 유효 초 (응답의 refresh_expires_in). 만료됐으면 0."""
    return max(0, int((session.expires_at - now()).total_seconds()))


def active_session_filter():
    """'살아 있는 세션' 조건(미폐기·미만료) — 관리자 집계·목록이 is_active_session 과 같은 기준을 쓰게 한다."""
    return (AuthSession.revoked_at.is_(None)) & (AuthSession.expires_at > now())


def revoke_by_id(db: Session, session_id: int) -> bool:
    """관리자 강제 폐기. 세션이 없으면 False, 이미 폐기됐으면 그대로 True(멱등)."""
    session = db.get(AuthSession, session_id)
    if session is None:
        return False
    if session.revoked_at is None:
        session.revoked_at = now()
        db.commit()
        audit.info("세션 강제 폐기: session_id=%s user_id=%s", session.id, session.user_id)
    return True


def revoke_all_for_user(
    db: Session, user_id: int, *, commit: bool = True, except_session_id: int | None = None
) -> int:
    """사용자의 살아 있는 세션을 모두 폐기하고 개수를 돌려준다 (비활성화·관리자 일괄 폐기).

    except_session_id 를 주면 그 세션만 남긴다 — 본인 비밀번호 변경에서 지금 쓰는 기기는 유지한다.
    """
    conditions = [AuthSession.user_id == user_id, active_session_filter()]
    if except_session_id is not None:
        conditions.append(AuthSession.id != except_session_id)
    sessions = (
        db.execute(select(AuthSession).where(*conditions))
        .scalars()
        .all()
    )
    revoked_at = now()
    for session in sessions:
        session.revoked_at = revoked_at
    if commit:
        db.commit()
    if sessions:
        audit.info("사용자 세션 일괄 폐기: user_id=%s count=%s", user_id, len(sessions))
    return len(sessions)


def purge_inactive_sessions(db: Session, *, retention: timedelta = timedelta(0), dry_run: bool = False) -> int:
    """만료되거나 폐기된 지 retention 이 지난 세션 행을 지운다(운영 CLI cleanup-auth). dry_run 이면 세기만 한다.

    지운 세션의 refresh 토큰은 어차피 쓸 수 없다(만료·폐기). 다만 행이 없으면 그 토큰으로 다시 시도해도
    "refresh 거부(폐기/만료)" 감사 기록이 남지 않고 폐기 시각도 사라지므로, 감사 추적이 필요하면 retention 을 둔다.
    """
    cutoff = now() - retention
    stale = (AuthSession.expires_at <= cutoff) | (AuthSession.revoked_at <= cutoff)
    if dry_run:
        return int(db.scalar(select(func.count()).select_from(AuthSession).where(stale)) or 0)
    result = db.execute(delete(AuthSession).where(stale).execution_options(synchronize_session=False))
    db.commit()
    return int(result.rowcount or 0)
