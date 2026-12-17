"""add clinical and pharmacy tables

Revision ID: 6c4fe8b05319
Revises: c8b1b9eeea4e
Create Date: 2026-12-17 16:00:11.732914

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '6c4fe8b05319'
down_revision = 'c8b1b9eeea4e'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'medicines',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('name_key', sa.String(length=255), nullable=False),
        sa.Column('stock_quantity', sa.Integer(), nullable=False),
        sa.Column('unit_price', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('low_stock_threshold', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.CheckConstraint('low_stock_threshold >= 0', name='ck_medicine_threshold'),
        sa.CheckConstraint('stock_quantity >= 0', name='ck_medicine_stock'),
        sa.CheckConstraint('unit_price >= 0', name='ck_medicine_price'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name_key', name='uq_medicines_name_key'),
    )
    op.create_table(
        'follow_up_requests',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('appointment_id', sa.Integer(), nullable=False),
        sa.Column('interval_days', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.CheckConstraint('interval_days > 0', name='ck_follow_up_interval'),
        sa.ForeignKeyConstraint(['appointment_id'], ['appointments.appointment_id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('appointment_id', name='uq_follow_ups_appointment'),
    )
    op.create_table(
        'visit_reports',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('appointment_id', sa.Integer(), nullable=False),
        sa.Column('author_id', sa.Integer(), nullable=False),
        sa.Column('severity', sa.String(length=10), nullable=False),
        sa.Column('diagnosis', sa.String(length=500), nullable=False),
        sa.Column('notes', sa.Text(), nullable=False),
        sa.Column('follow_up_needed', sa.Boolean(), nullable=False),
        sa.Column('published_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint("severity IN ('danger', 'safe', 'simple')", name='ck_visit_severity'),
        sa.ForeignKeyConstraint(['appointment_id'], ['appointments.appointment_id']),
        sa.ForeignKeyConstraint(['author_id'], ['doctors.user_id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('appointment_id', name='uq_visit_reports_appointment'),
    )
    op.create_table(
        'prescriptions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('report_id', sa.Integer(), nullable=False),
        sa.Column('dispensed_by', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=24), nullable=False),
        sa.Column('issued_at', sa.DateTime(), nullable=False),
        sa.Column('processed_at', sa.DateTime(), nullable=True),
        sa.CheckConstraint("status IN ('New', 'Dispensed', 'Partially Dispensed', 'Unavailable')", name='ck_prescription_status'),
        sa.ForeignKeyConstraint(['dispensed_by'], ['users.id']),
        sa.ForeignKeyConstraint(['report_id'], ['visit_reports.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('report_id', name='uq_prescriptions_report'),
    )
    op.create_table(
        'prescription_items',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('prescription_id', sa.Integer(), nullable=False),
        sa.Column('medicine_id', sa.Integer(), nullable=False),
        sa.Column('dose', sa.String(length=120), nullable=False),
        sa.Column('duration_days', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('dispensed_quantity', sa.Integer(), nullable=False),
        sa.CheckConstraint('dispensed_quantity >= 0 AND dispensed_quantity <= quantity', name='ck_item_dispensed'),
        sa.CheckConstraint('duration_days > 0 AND quantity > 0', name='ck_prescription_item_amounts'),
        sa.ForeignKeyConstraint(['medicine_id'], ['medicines.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['prescription_id'], ['prescriptions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('prescription_id', 'medicine_id', name='uq_prescription_item_medicine'),
    )
    op.create_index('ix_prescription_items_medicine_id', 'prescription_items', ['medicine_id'])

    op.create_table(
        'stock_movements',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('prescription_item_id', sa.Integer(), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint('quantity > 0', name='ck_stock_movement_quantity'),
        sa.ForeignKeyConstraint(['prescription_item_id'], ['prescription_items.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('prescription_item_id', name='uq_stock_movement_item'),
    )


def downgrade():
    op.drop_table('stock_movements')
    op.drop_table('prescription_items')
    op.drop_table('prescriptions')
    op.drop_table('visit_reports')
    op.drop_table('follow_up_requests')
    op.drop_table('medicines')
