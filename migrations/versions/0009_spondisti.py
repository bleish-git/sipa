"""Registro spondisti, presenze e versamenti."""
from alembic import op
import sqlalchemy as sa
revision='0009_spondisti'
down_revision='0008_attivita_dettaglio_tipologie'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('mercatino_spondisti',sa.Column('id',sa.String(36),primary_key=True),*[sa.Column(k,sa.String(n),nullable=False) for k,n in [('nome',100),('cognome',100),('partita_iva',30),('codice_fiscale',30),('comune',150),('indirizzo',300)]],sa.Column('note',sa.Text,nullable=False))
    op.create_table('mercatino_spondisti_presenze',sa.Column('id',sa.String(36),primary_key=True),sa.Column('spondista_id',sa.String(36),sa.ForeignKey('mercatino_spondisti.id'),nullable=False),sa.Column('giornata_id',sa.Integer,sa.ForeignKey('mercatino_giornate.id'),nullable=False),sa.Column('data',sa.Date,nullable=False),sa.Column('posizione',sa.String(300),nullable=False),sa.Column('superficie',sa.Numeric(10,2)),sa.Column('importo_dovuto',sa.Numeric(10,2),nullable=False),sa.Column('data_consegna',sa.Date),sa.Column('note',sa.Text,nullable=False),sa.UniqueConstraint('spondista_id','giornata_id','data',name='uq_spondista_presenza'),sa.CheckConstraint('importo_dovuto >= 0'),sa.CheckConstraint('superficie >= 0'))
    op.create_table('mercatino_spondisti_versamenti',sa.Column('id',sa.String(36),primary_key=True),sa.Column('presenza_id',sa.String(36),sa.ForeignKey('mercatino_spondisti_presenze.id'),nullable=False),sa.Column('data_versamento',sa.Date,nullable=False),sa.Column('data_esibizione',sa.Date,nullable=False),sa.Column('importo',sa.Numeric(10,2),nullable=False),sa.Column('estremi',sa.String(300),nullable=False),sa.Column('note',sa.Text,nullable=False),sa.CheckConstraint('importo > 0'))
    for t,c in [('mercatino_spondisti_presenze','spondista_id'),('mercatino_spondisti_presenze','giornata_id'),('mercatino_spondisti_versamenti','presenza_id')]: op.create_index('ix_'+t+'_'+c,t,[c])
def downgrade():
    raise RuntimeError('Ripristinare il backup precedente alla migrazione.')
