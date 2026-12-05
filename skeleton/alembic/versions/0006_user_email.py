"""users.email + nullable hashed_password (회원가입 · SSO 자리)

Revision ID: 0006_user_email
Revises: 0005_login_throttle_per_ip
Create Date: 2026-11-18 00:00:00

공통 백엔드 동기화(2026-12-05)에서 번호를 0005 → 0006 으로 옮겼다. nextjs 판에서 먼저 0005_user_email 로
만들어졌고, vite 판의 0005_login_throttle_per_ip 와 같은 번호로 갈라져 있었다.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_user_email"
down_revision: str | None = "0005_login_throttle_per_ip"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # batch_alter_table: PostgreSQL 에서는 일반 ALTER 로, SQLite 에서는 테이블 재작성으로 실행된다
    # (SQLite 는 ALTER COLUMN 을 지원하지 않는다 — 로컬 점검용 SQLite 에서도 같은 리비전이 돌게 한다).
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("email", sa.String(length=254), nullable=True))
        batch.alter_column("hashed_password", existing_type=sa.String(length=255), nullable=True)
        batch.create_index(batch.f("ix_users_email"), ["email"], unique=True)


def downgrade() -> None:
    # ⚠️ 비밀번호 없는 계정(SSO 전용)이 있으면 NOT NULL 로 되돌릴 수 없다 — 먼저 그 계정을 정리한다.
    with op.batch_alter_table("users") as batch:
        batch.drop_index(batch.f("ix_users_email"))
        batch.alter_column("hashed_password", existing_type=sa.String(length=255), nullable=False)
        batch.drop_column("email")
