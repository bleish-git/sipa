"""Fascicoli univoci, identificativo fiscale, storico provvedimenti e allegati."""
import re
from datetime import date
from collections import Counter
import sqlalchemy as sa
from alembic import op

revision = '0010_attivita_provvedimenti'
down_revision = '0009_spondisti'
branch_labels = None
depends_on = None

def upgrade():
    conn = op.get_bind()
    rows = conn.execute(sa.text('SELECT id, numero_fascicolo, data_sospensione_inizio, data_sospensione_fine FROM attivita_economiche ORDER BY id')).mappings().all()
    counts = Counter(r['numero_fascicolo'] for r in rows if (r['numero_fascicolo'] or '').strip())
    duplicates = [n for n, count in counts.items() if count > 1]
    if duplicates:
        raise RuntimeError('Fascicoli duplicati: correggere prima della migrazione: ' + ', '.join(duplicates))
    progress = {}
    for n in counts:
        m = re.fullmatch(r'([0-9]{4})\.([0-9]{3})', n)
        if m:
            year, seq = map(int, m.groups())
            progress[year] = max(progress.get(year, 0), seq)
    # Assegna un numero soltanto ai fascicoli senza numero, senza rinumerare quelli esistenti.
    year = date.today().year
    blanks = [r for r in rows if not (r['numero_fascicolo'] or '').strip()]
    if progress.get(year, 0) + len(blanks) > 999:
        raise RuntimeError('Progressivo fascicoli esaurito per l’anno corrente.')
    for r in blanks:
        progress[year] = progress.get(year, 0) + 1
        conn.execute(sa.text('UPDATE attivita_economiche SET numero_fascicolo=:n WHERE id=:id'),
                     {'n': f'{year:04d}.{progress[year]:03d}', 'id': r['id']})
    with op.batch_alter_table('attivita_economiche') as batch:
        batch.add_column(sa.Column('partita_iva_cf', sa.String(32), nullable=False, server_default=''))
        batch.create_unique_constraint('uq_attivita_numero_fascicolo', ['numero_fascicolo'])
        batch.create_index('ix_attivita_economiche_partita_iva_cf', ['partita_iva_cf'])
    op.create_table('attivita_progressivi', sa.Column('anno', sa.Integer, primary_key=True),
                    sa.Column('ultimo', sa.Integer, nullable=False))
    for year, seq in progress.items():
        conn.execute(sa.text('INSERT INTO attivita_progressivi (anno, ultimo) VALUES (:a,:u)'), {'a':year,'u':seq})
    op.create_table('attivita_provvedimenti',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('attivita_id', sa.Integer, sa.ForeignKey('attivita_economiche.id'), nullable=False),
        sa.Column('data', sa.Date, nullable=False),
        sa.Column('tipologia', sa.String(80), nullable=False),
        sa.Column('numero', sa.String(120), nullable=False),
        sa.Column('protocollo', sa.String(120), nullable=False),
        sa.Column('descrizione', sa.Text, nullable=False),
        sa.Column('stato', sa.String(20), nullable=False),
        sa.Column('note', sa.Text, nullable=False),
        sa.Column('data_sospensione_inizio', sa.Date),
        sa.Column('data_sospensione_fine', sa.Date))
    op.create_index('ix_attivita_provvedimenti_attivita_id','attivita_provvedimenti',['attivita_id'])
    op.create_table('attivita_allegati',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('provvedimento_id', sa.Integer, sa.ForeignKey('attivita_provvedimenti.id'), nullable=False),
        sa.Column('nome', sa.String(255), nullable=False),
        sa.Column('contenuto', sa.LargeBinary, nullable=False),
        sa.Column('dimensione', sa.Integer, nullable=False))
    op.create_index('ix_attivita_allegati_provvedimento_id','attivita_allegati',['provvedimento_id'])
    for r in rows:
        start, end = r['data_sospensione_inizio'], r['data_sospensione_fine']
        if start is not None:
            # SQLite raw SELECT may return ISO strings: typed parameters via table.
            if isinstance(start,str): start=date.fromisoformat(start)
            if isinstance(end,str): end=date.fromisoformat(end)
            tab = sa.table('attivita_provvedimenti', sa.column('attivita_id',sa.Integer), sa.column('data',sa.Date),
                sa.column('tipologia'),sa.column('numero'),sa.column('protocollo'),sa.column('descrizione'),
                sa.column('stato'),sa.column('note'),sa.column('data_sospensione_inizio',sa.Date),sa.column('data_sospensione_fine',sa.Date))
            conn.execute(tab.insert().values(attivita_id=r['id'],data=start,tipologia='Sospensione',numero='',protocollo='',
                descrizione='Sospensione preesistente',stato='Attivo',note='Trasferita dal registro precedente.',
                data_sospensione_inizio=start,data_sospensione_fine=end))

def downgrade():
    raise RuntimeError('Ripristinare il backup precedente alla migrazione.')
