"""Add defensive duration and equipment quantity checks.

Revision ID: b7d4e2a91c60
Revises: 7fa2c91d5e30
"""

from alembic import op


revision = "b7d4e2a91c60"
down_revision = "7fa2c91d5e30"
branch_labels = None
depends_on = None


def _is_sqlite():
    return op.get_bind().dialect.name == "sqlite"


def _set_sqlite_foreign_keys(enabled):
    if _is_sqlite():
        op.execute(f"PRAGMA foreign_keys={'ON' if enabled else 'OFF'}")


def upgrade():
    # SQLite's batch table rebuild cannot drop a parent table while other
    # tables reference it. Disable foreign keys before any statement opens a
    # transaction; PRAGMA foreign_keys is a no-op inside a transaction.
    _set_sqlite_foreign_keys(False)
    try:
        # Older versions allowed invalid values. Normalize only those rows
        # before adding constraints so an existing database can be upgraded
        # safely. Valid values are left unchanged; 30 minutes is the
        # application's existing fallback consultation duration.
        op.execute(
            "UPDATE doctors SET consultation_minutes = 30 "
            "WHERE consultation_minutes IS NULL OR consultation_minutes <= 0"
        )
        op.execute(
            "UPDATE equipment_requests SET quantity = 1 WHERE quantity <= 0"
        )
        op.execute(
            "UPDATE equipment_requests SET quantity = 1000000000 "
            "WHERE quantity > 1000000000"
        )

        if _is_sqlite():
            with op.batch_alter_table("doctors", schema=None) as batch_op:
                batch_op.create_check_constraint(
                    "ck_doctor_consultation_minutes",
                    "consultation_minutes > 0",
                )
            with op.batch_alter_table("equipment_requests", schema=None) as batch_op:
                batch_op.create_check_constraint(
                    "ck_equipment_quantity_upper",
                    "quantity <= 1000000000",
                )
        else:
            op.create_check_constraint(
                "ck_doctor_consultation_minutes",
                "doctors",
                "consultation_minutes > 0",
            )
            op.create_check_constraint(
                "ck_equipment_quantity_upper",
                "equipment_requests",
                "quantity <= 1000000000",
            )
    finally:
        _set_sqlite_foreign_keys(True)


def downgrade():
    _set_sqlite_foreign_keys(False)
    try:
        if _is_sqlite():
            with op.batch_alter_table("equipment_requests", schema=None) as batch_op:
                batch_op.drop_constraint("ck_equipment_quantity_upper", type_="check")
            with op.batch_alter_table("doctors", schema=None) as batch_op:
                batch_op.drop_constraint("ck_doctor_consultation_minutes", type_="check")
        else:
            op.drop_constraint(
                "ck_equipment_quantity_upper", "equipment_requests", type_="check"
            )
            op.drop_constraint(
                "ck_doctor_consultation_minutes", "doctors", type_="check"
            )
    finally:
        _set_sqlite_foreign_keys(True)
