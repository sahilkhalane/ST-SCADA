"""Add access and organization metadata without rewriting readings or acknowledgements."""

from pathlib import Path

from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    for sql in Path(__file__).with_suffix(".sql").read_text().split(";"):
        if sql.strip():
            op.execute(sql)


def downgrade():
    raise RuntimeError(
        "Restore the pre-upgrade backup to a separate database to retain account history."
    )
