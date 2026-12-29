"""Catalogo delle tipologie dei provvedimenti, con semantica sospensione."""
import sqlalchemy as sa
from alembic import op
from unicodedata import normalize

revision = '0011_tipo_provvedimento'
down_revision = '0010_attivita_provvedimenti'
branch_labels = None
depends_on = None

def upgrade():
    conn = op.get_bind()
    tipi = ('Sospensione','Autorizzazione','Ampliamento','Modifica','SCIA','Richiesta','Subingresso','Revoca','Altro')
    names = list(dict.fromkeys([*tipi, *conn.execute(sa.text(
        'SELECT DISTINCT tipologia FROM attivita_provvedimenti')).scalars()]))
    keys = [normalize('NFC', n).casefold() for n in names]
    if len(set(keys)) != len(keys):
        raise RuntimeError('Tipologie preesistenti duplicate per maiuscole/minuscole: verificare catalogo.')
    table = op.create_table('attivita_tipi_provvedimento',
        sa.Column('nome',sa.String(80),primary_key=True),
        sa.Column('chiave',sa.String(240),nullable=False,unique=True),
        sa.Column('sospensione',sa.Boolean,nullable=False))
    op.bulk_insert(table,[dict(nome=n,chiave=k,sospensione=n=='Sospensione') for n,k in zip(names,keys)])
    with op.batch_alter_table('attivita_provvedimenti') as batch:
        batch.create_foreign_key('fk_provvedimenti_tipo','attivita_tipi_provvedimento',['tipologia'],['nome'],onupdate='CASCADE')
        batch.create_index('ix_attivita_provvedimenti_tipologia',['tipologia'])

def downgrade():
    raise RuntimeError('Ripristinare il backup precedente alla migrazione.')
