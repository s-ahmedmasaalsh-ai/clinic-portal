"""Add optional Person 3 bonus workflows.

Revision ID: 7fa2c91d5e30
Revises: 4f21a7c9b63d
"""

import sqlalchemy as sa
from alembic import op

revision = "7fa2c91d5e30"
down_revision = "4f21a7c9b63d"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "lab_requests",
        sa.Column("specimen_id", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "uq_lab_requests_specimen_id",
        "lab_requests",
        ["specimen_id"],
        unique=True,
    )
    op.add_column(
        "lab_results",
        sa.Column(
            "is_critical",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )

    op.create_table(
        "lab_specimen_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("lab_request_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"], name="fk_lab_specimen_events_actor"
        ),
        sa.ForeignKeyConstraint(
            ["lab_request_id"],
            ["lab_requests.lab_request_id"],
            name="fk_lab_specimen_events_request",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_lab_specimen_events_request_time",
        "lab_specimen_events",
        ["lab_request_id", "created_at"],
    )

    op.create_table(
        "equipment_assets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("asset_tag", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("next_maintenance_date", sa.Date(), nullable=True),
        sa.Column("calibration_due_date", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name="fk_equipment_assets_creator"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_tag", name="uq_equipment_assets_asset_tag"),
    )
    op.create_index(
        "ix_equipment_assets_maintenance_due",
        "equipment_assets",
        ["next_maintenance_date"],
    )
    op.create_index(
        "ix_equipment_assets_calibration_due",
        "equipment_assets",
        ["calibration_due_date"],
    )

    op.create_table(
        "equipment_maintenance",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("maintenance_type", sa.String(length=24), nullable=False),
        sa.Column("performed_on", sa.Date(), nullable=False),
        sa.Column("next_due_date", sa.Date(), nullable=True),
        sa.Column("manager_id", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "maintenance_type IN ('Maintenance', 'Calibration')",
            name="ck_equipment_maintenance_type",
        ),
        sa.ForeignKeyConstraint(
            ["asset_id"],
            ["equipment_assets.id"],
            name="fk_equipment_maintenance_asset",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["manager_id"], ["users.id"], name="fk_equipment_maintenance_manager"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_equipment_maintenance_asset_date",
        "equipment_maintenance",
        ["asset_id", "performed_on"],
    )


def downgrade():
    op.drop_index(
        "ix_equipment_maintenance_asset_date", table_name="equipment_maintenance"
    )
    op.drop_table("equipment_maintenance")
    op.drop_index("ix_equipment_assets_calibration_due", table_name="equipment_assets")
    op.drop_index("ix_equipment_assets_maintenance_due", table_name="equipment_assets")
    op.drop_table("equipment_assets")
    op.drop_index(
        "ix_lab_specimen_events_request_time", table_name="lab_specimen_events"
    )
    op.drop_table("lab_specimen_events")
    op.drop_column("lab_results", "is_critical")
    op.drop_index("uq_lab_requests_specimen_id", table_name="lab_requests")
    op.drop_column("lab_requests", "specimen_id")
