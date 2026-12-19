import sqlalchemy as sa
from alembic import op

revision = "4f21a7c9b63d"
down_revision = "6c4fe8b05319"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "lab_requests",
        sa.Column("lab_request_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("doctor_id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("test_name", sa.String(length=120), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("urgency", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["appointment_id"], ["appointments.appointment_id"]),
        sa.ForeignKeyConstraint(["doctor_id"], ["doctors.user_id"]),
        sa.ForeignKeyConstraint(["patient_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("lab_request_id"),
    )
    op.create_index(
        "ix_lab_requests_appointment_id", "lab_requests", ["appointment_id"]
    )
    op.create_index("ix_lab_requests_doctor_id", "lab_requests", ["doctor_id"])
    op.create_index("ix_lab_requests_patient_id", "lab_requests", ["patient_id"])
    op.create_index("ix_lab_requests_status", "lab_requests", ["status"])
    op.create_index(
        "ix_lab_requests_patient_status", "lab_requests", ["patient_id", "status"]
    )
    op.create_index(
        "ix_lab_requests_doctor_status", "lab_requests", ["doctor_id", "status"]
    )
    op.create_index(
        "ix_lab_requests_status_created", "lab_requests", ["status", "created_at"]
    )

    op.create_table(
        "lab_results",
        sa.Column("lab_result_id", sa.Integer(), nullable=False),
        sa.Column("lab_request_id", sa.Integer(), nullable=False),
        sa.Column("values_json", sa.JSON(), nullable=False),
        sa.Column("comments", sa.String(length=1000), nullable=True),
        sa.Column("entered_by", sa.Integer(), nullable=False),
        sa.Column("published_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["entered_by"], ["users.id"], name="fk_lab_results_technician"
        ),
        sa.ForeignKeyConstraint(
            ["lab_request_id"],
            ["lab_requests.lab_request_id"],
            name="fk_lab_results_request",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("lab_result_id"),
        sa.UniqueConstraint("lab_request_id", name="uq_lab_results_request"),
    )

    op.create_table(
        "equipment_requests",
        sa.Column("equipment_request_id", sa.Integer(), nullable=False),
        sa.Column("doctor_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=True),
        sa.Column("item_name", sa.String(length=120), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("urgency", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("manager_note", sa.String(length=500), nullable=True),
        sa.Column("expected_date", sa.Date(), nullable=True),
        sa.Column("manager_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_equipment_quantity_positive"),
        sa.ForeignKeyConstraint(["doctor_id"], ["doctors.user_id"]),
        sa.ForeignKeyConstraint(["manager_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["patient_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("equipment_request_id"),
    )
    op.create_index(
        "ix_equipment_requests_doctor_id", "equipment_requests", ["doctor_id"]
    )
    op.create_index(
        "ix_equipment_requests_patient_id", "equipment_requests", ["patient_id"]
    )
    op.create_index("ix_equipment_requests_status", "equipment_requests", ["status"])
    op.create_index(
        "ix_equipment_requests_status_urgency",
        "equipment_requests",
        ["status", "urgency"],
    )
    op.create_index(
        "ix_equipment_requests_doctor_created",
        "equipment_requests",
        ["doctor_id", "created_at"],
    )


def downgrade():
    op.drop_index(
        "ix_equipment_requests_doctor_created", table_name="equipment_requests"
    )
    op.drop_index(
        "ix_equipment_requests_status_urgency", table_name="equipment_requests"
    )
    op.drop_index("ix_equipment_requests_status", table_name="equipment_requests")
    op.drop_index("ix_equipment_requests_patient_id", table_name="equipment_requests")
    op.drop_index("ix_equipment_requests_doctor_id", table_name="equipment_requests")
    op.drop_table("equipment_requests")
    op.drop_table("lab_results")
    op.drop_index("ix_lab_requests_status_created", table_name="lab_requests")
    op.drop_index("ix_lab_requests_doctor_status", table_name="lab_requests")
    op.drop_index("ix_lab_requests_patient_status", table_name="lab_requests")
    op.drop_index("ix_lab_requests_status", table_name="lab_requests")
    op.drop_index("ix_lab_requests_patient_id", table_name="lab_requests")
    op.drop_index("ix_lab_requests_doctor_id", table_name="lab_requests")
    op.drop_index("ix_lab_requests_appointment_id", table_name="lab_requests")
    op.drop_table("lab_requests")
