"""Operational policy, MFA, gateway metrics and audit context."""

from pathlib import Path

from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    for sql in Path(__file__).with_suffix(".sql").read_text().split(";"):
        if sql.strip():
            op.execute(sql)


def downgrade():
    raise RuntimeError(
        "Restore the pre-upgrade backup to a separate database to retain account history."
    )
