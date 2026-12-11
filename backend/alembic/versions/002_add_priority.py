"""Real schema evolution: retain old tickets and backfill normal priority."""
from alembic import op
import sqlalchemy as sa
revision = '002'
down_revision = '001'
branch_labels = None
depends_on = None

def upgrade():
    with op.batch_alter_table('tickets') as batch:
        batch.add_column(sa.Column('priority',sa.String(10),nullable=False,server_default='normal'))
        batch.create_check_constraint('ck_ticket_priority',"priority IN ('low','normal','high')")
        batch.create_index('ix_tickets_status_created',['status','created_at'])

def downgrade():
    with op.batch_alter_table('tickets') as batch:
        batch.drop_index('ix_tickets_status_created')
        batch.drop_constraint('ck_ticket_priority',type_='check')
        batch.drop_column('priority')
