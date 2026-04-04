"""initial_schema

Revision ID: 3b27dd155d20
Revises:
Create Date: 2026-03-26

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '3b27dd155d20'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('anonymous_id', sa.String(64), nullable=False, unique=True),
        sa.Column('device_public_key', postgresql.BYTEA(), nullable=False),
        sa.Column('device_fingerprint', sa.String(64), nullable=False),
        sa.Column('jurisdiction_id', sa.String(100), nullable=False),
        sa.Column('data_retention_days', sa.Integer(), default=90),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('last_seen', sa.DateTime(timezone=True)),
        sa.CheckConstraint("anonymous_id ~ '^[A-Za-z0-9-_]{32,64}$'", name='valid_anonymous_id'),
    )
    op.create_index('ix_users_anonymous_id', 'users', ['anonymous_id'], unique=True)
    op.create_index('ix_users_device_fingerprint', 'users', ['device_fingerprint'])
    op.create_index('ix_users_jurisdiction_id', 'users', ['jurisdiction_id'])

    op.create_table(
        'meeting_locations',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('facility_name', sa.String(255), nullable=False),
        sa.Column('street_address', sa.String(255), nullable=False),
        sa.Column('city', sa.String(100), nullable=False),
        sa.Column('state', sa.String(50), nullable=False),
        sa.Column('zip_code', sa.String(20), nullable=False),
        sa.Column('primary_geohash', sa.String(7), nullable=False),
        sa.Column('acceptable_geohashes', postgresql.JSONB(), nullable=False, server_default='[]'),
        sa.Column('geofence_radius_meters', sa.Integer(), default=50),
        sa.Column('verified_by', sa.String(100), nullable=False),
        sa.Column('verification_method', sa.String(50), nullable=False),
        sa.Column('verified_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("LENGTH(primary_geohash) = 7", name='geohash_length'),
        sa.CheckConstraint("primary_geohash ~ '^[0-9b-hjkmnp-z]+$'", name='geohash_format'),
    )
    op.create_index('ix_meeting_locations_primary_geohash', 'meeting_locations', ['primary_geohash'])

    op.create_table(
        'meeting_schedules',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('location_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('meeting_locations.id'), nullable=False),
        sa.Column('meeting_name', sa.String(255), nullable=False),
        sa.Column('meeting_type', sa.String(50), nullable=False),
        sa.Column('day_of_week', sa.Integer(), nullable=False),
        sa.Column('start_time', sa.Time(), nullable=False),
        sa.Column('duration_minutes', sa.Integer(), nullable=False),
        sa.Column('effective_start_date', sa.Date(), nullable=False),
        sa.Column('effective_end_date', sa.Date()),
        sa.Column('county_jurisdiction', sa.String(100), nullable=False),
        sa.Column('approved_by', sa.String(100), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        'meeting_instances',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('schedule_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('meeting_schedules.id'), nullable=False),
        sa.Column('meeting_date', sa.Date(), nullable=False),
        sa.Column('start_time', sa.DateTime(timezone=True), nullable=False),
        sa.Column('end_time', sa.DateTime(timezone=True), nullable=False),
        sa.Column('session_token', sa.String(32), nullable=False, unique=True),
        sa.Column('meeting_salt', sa.String(32), nullable=False),
        sa.Column('is_cancelled', sa.Boolean(), default=False),
        sa.UniqueConstraint('schedule_id', 'meeting_date', name='unique_schedule_date'),
    )
    op.create_index('ix_meeting_instances_meeting_date', 'meeting_instances', ['meeting_date'])
    op.create_index('ix_meeting_instances_session_token', 'meeting_instances', ['session_token'], unique=True)
    op.create_index('ix_meeting_instances_is_cancelled', 'meeting_instances', ['is_cancelled'])

    op.create_table(
        'stamps',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id'), nullable=False),
        sa.Column('instance_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('meeting_instances.id'), nullable=False),
        sa.Column('check_in_geohash', sa.String(7), nullable=False),
        sa.Column('check_in_timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('check_in_latitude', sa.Numeric(10, 7)),
        sa.Column('check_in_longitude', sa.Numeric(10, 7)),
        sa.Column('check_out_geohash', sa.String(7), nullable=False),
        sa.Column('check_out_timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('check_out_latitude', sa.Numeric(10, 7)),
        sa.Column('check_out_longitude', sa.Numeric(10, 7)),
        sa.Column('actual_duration_minutes', sa.Integer(), nullable=False),
        sa.Column('required_duration_minutes', sa.Integer(), nullable=False),
        sa.Column('is_duration_valid', sa.Boolean(), nullable=False),
        sa.Column('check_in_signature', sa.Text(), nullable=False),
        sa.Column('check_out_signature', sa.Text(), nullable=False),
        sa.Column('user_commitment', sa.String(64), nullable=False),
        sa.Column('server_challenge_nonce', sa.String(64), nullable=False),
        sa.Column('challenge_response', sa.String(64), nullable=False),
        sa.Column('validation_status', sa.String(20), nullable=False, server_default='pending'),
        sa.Column('validation_timestamp', sa.DateTime(timezone=True)),
        sa.Column('validated_by', sa.String(100)),
        sa.Column('qr_rotation_indexes_used', postgresql.JSONB(), server_default='[]'),
        sa.CheckConstraint("check_in_geohash ~ '^[0-9b-hjkmnp-z]+$'", name='valid_checkin_geohash'),
        sa.CheckConstraint("LENGTH(check_in_geohash) = 7", name='checkin_geohash_length'),
    )
    op.create_index('ix_stamps_user_id', 'stamps', ['user_id'])
    op.create_index('ix_stamps_instance_id', 'stamps', ['instance_id'])
    op.create_index('ix_stamps_check_in_timestamp', 'stamps', ['check_in_timestamp'])
    op.create_index('ix_stamps_is_duration_valid', 'stamps', ['is_duration_valid'])
    op.create_index('ix_stamps_user_commitment', 'stamps', ['user_commitment'])
    op.create_index('ix_stamps_validation_status', 'stamps', ['validation_status'])
    op.create_index('idx_stamps_user_date', 'stamps', ['user_id', 'check_in_timestamp'])


def downgrade() -> None:
    op.drop_table('stamps')
    op.drop_table('meeting_instances')
    op.drop_table('meeting_schedules')
    op.drop_table('meeting_locations')
    op.drop_table('users')
