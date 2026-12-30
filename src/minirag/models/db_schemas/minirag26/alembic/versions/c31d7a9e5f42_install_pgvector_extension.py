"""Install the pgvector extension in the shared public schema.

Revision ID: c31d7a9e5f42
Revises: a68c4d91f203
"""

from typing import Sequence, Union

from alembic import op

revision: str = "c31d7a9e5f42"
down_revision: Union[str, Sequence[str], None] = "a68c4d91f203"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Keep the extension in public so it is shared by isolated test schemas
    # and application schemas. The pgvector image supplies the extension files.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")


def downgrade() -> None:
    # The extension is shared infrastructure and may be used by other schemas.
    # Do not drop it when rolling back this application's schema.
    pass
