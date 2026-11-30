"""doubts and doubt_replies schema

Revision ID: 0003_doubts_and_replies
Revises: 0002_auth_classrooms
Create Date: 2026-11-29 21:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_doubts_and_replies"
down_revision: Union[str, None] = "0002_auth_classrooms"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "doubts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("student_id", sa.String(length=36), nullable=False),
        sa.Column("classroom_id", sa.String(length=36), nullable=False),
        sa.Column("subject", sa.String(length=100), nullable=True),
        sa.Column("original_transcript", sa.Text(), nullable=False),
        sa.Column("structured_title", sa.String(length=300), nullable=False),
        sa.Column("structured_question", sa.Text(), nullable=False),
        sa.Column("topic", sa.String(length=150), nullable=True),
        sa.Column("subtopic", sa.String(length=150), nullable=True),
        sa.Column("context_notes", sa.Text(), nullable=True),
        sa.Column("original_language", sa.String(length=20), nullable=False, server_default="en"),
        sa.Column("is_anonymous", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("priority", sa.String(length=20), nullable=False, server_default="NORMAL"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="SUBMITTED"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["classroom_id"], ["classrooms.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_doubts_student_id", "doubts", ["student_id"], unique=False)
    op.create_index("ix_doubts_classroom_id", "doubts", ["classroom_id"], unique=False)
    op.create_index("ix_doubts_subject", "doubts", ["subject"], unique=False)
    op.create_index("ix_doubts_topic", "doubts", ["topic"], unique=False)
    op.create_index("ix_doubts_priority", "doubts", ["priority"], unique=False)
    op.create_index("ix_doubts_status", "doubts", ["status"], unique=False)
    op.create_index("ix_doubts_classroom_status", "doubts", ["classroom_id", "status"], unique=False)
    op.create_index("ix_doubts_student_created", "doubts", ["student_id", "created_at"], unique=False)

    op.create_table(
        "doubt_replies",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("doubt_id", sa.String(length=36), nullable=False),
        sa.Column("author_id", sa.String(length=36), nullable=False),
        sa.Column("author_role", sa.String(length=20), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["doubt_id"], ["doubts.id"]),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_doubt_replies_doubt_id", "doubt_replies", ["doubt_id"], unique=False)
    op.create_index("ix_doubt_replies_author_id", "doubt_replies", ["author_id"], unique=False)


def downgrade() -> None:
    op.drop_table("doubt_replies")
    op.drop_table("doubts")
