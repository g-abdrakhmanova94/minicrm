"""Initial live schema without ticket priority. Must be applied before 002."""
from alembic import op
import sqlalchemy as sa
revision = '001'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('clients',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('name',sa.String(120),nullable=False),
        sa.Column('email',sa.String(254),nullable=False,unique=True),
        sa.Column('company',sa.String(120)),
        sa.Column('archived_at',sa.DateTime(timezone=True)),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
        sa.CheckConstraint('length(trim(name)) BETWEEN 1 AND 120',name='ck_client_name'))
    op.create_table('tickets',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('client_id',sa.Integer(),sa.ForeignKey('clients.id',ondelete='RESTRICT'),nullable=False),
        sa.Column('title',sa.String(160),nullable=False),
        sa.Column('description',sa.String(4000),nullable=False),
        sa.Column('status',sa.String(20),nullable=False),
        sa.Column('archived_at',sa.DateTime(timezone=True)),
        sa.Column('closed_at',sa.DateTime(timezone=True)),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
        sa.CheckConstraint("status IN ('open','in_progress','closed')",name='ck_ticket_status'),
        sa.CheckConstraint('length(trim(title)) BETWEEN 1 AND 160',name='ck_ticket_title'))
    op.create_index('ix_tickets_client_id','tickets',['client_id'])
    op.create_table('ticket_events',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('ticket_id',sa.Integer(),sa.ForeignKey('tickets.id',ondelete='RESTRICT'),nullable=False),
        sa.Column('event_type',sa.String(20),nullable=False),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
        sa.CheckConstraint("event_type IN ('created','closed')",name='ck_event_type'),
        sa.UniqueConstraint('ticket_id','event_type',name='uq_ticket_event_type'))
    op.create_index('ix_ticket_events_ticket_id','ticket_events',['ticket_id'])

def downgrade():
    op.drop_table('ticket_events')
    op.drop_table('tickets')
    op.drop_table('clients')
