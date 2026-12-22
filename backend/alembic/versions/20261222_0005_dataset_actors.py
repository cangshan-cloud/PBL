"""Record the accounts responsible for dataset creation and first publication."""

from alembic import op
import sqlalchemy as sa


revision = "20261222_0005"
down_revision = "20261010_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("dataset_versions") as batch:
        for action in ("created", "published"):
            column = f"{action}_by_username"
            batch.add_column(sa.Column(column, sa.String(50), nullable=True))
            batch.create_foreign_key(f"fk_dataset_{action}_by", "users", [column], ["username"])


def downgrade() -> None:
    with op.batch_alter_table("dataset_versions") as batch:
        for action in ("published", "created"):
            batch.drop_constraint(f"fk_dataset_{action}_by", type_="foreignkey")
            batch.drop_column(f"{action}_by_username")
