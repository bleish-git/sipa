"""Esporta in PDF le stesse righe dell'elenco filtrato di SIPA."""
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, KeepTogether


def stampa_pdf(records, ricerca='', filtro='Tutte', destinazione=None, anno=None):
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    target = Path(destinazione).expanduser() if destinazione else __import__('output_settings').export_path('attivita_commerciali','pdf')
    target.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    small = ParagraphStyle('cellula', parent=styles['BodyText'], fontName='Helvetica', fontSize=7.5, leading=10)
    bold_cell = ParagraphStyle('nome_attivita', parent=small, fontName='Helvetica-Bold')
    state_colors = {
        'Attiva': '#388E3C',
        'Da iniziare': '#EF6C00',
        'Sospesa': '#FF8F00',
        'Cessata': '#C62828',
    }
    heading = ParagraphStyle('testata', parent=styles['Title'], fontSize=16, leading=20, alignment=TA_CENTER)
    doc = SimpleDocTemplate(str(target), pagesize=landscape(A4), rightMargin=14*mm, leftMargin=14*mm,
                            topMargin=16*mm, bottomMargin=14*mm,title='Elenco attività commerciali')
    def cell(value):
        return Paragraph(escape(str(value or '')), small)
    rows = [[cell(v) for v in ('Fascicolo', 'Denominazione / P. IVA - C.F.', 'Indirizzo', 'Stato', 'Descrizione')]]
    for r in records:
        nome = Paragraph(escape(str(r.get('nome') or '')) + '<br/>' + escape(str(r.get('partita_iva_cf') or '')), bold_cell)
        stato = str(r.get('stato') or '')
        stato_style = ParagraphStyle('stato_' + stato, parent=small,
                                     textColor=colors.HexColor(state_colors.get(stato, '#374151')),
                                     fontName='Helvetica-Bold')
        rows.append([cell(r.get('numero_fascicolo')), nome, cell(r.get('indirizzo')),
                     Paragraph(escape(stato), stato_style), cell(r.get('descrizione'))])
    if len(rows) == 1:
        rows.append([cell('Nessuna attività corrispondente ai filtri')] + [''] * 4)
    table = Table(rows, colWidths=[28*mm, 66*mm, 60*mm, 26*mm, 85*mm], repeatRows=1, splitInRow=1, hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor('#E9EFF5')),
                               ('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),0.3,colors.HexColor('#CFD8E3')),
                               ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F7F9FB')]),
                               ('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),
                               ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
    data_stampa = datetime.now().strftime('%d/%m/%Y %H:%M')
    # L'anno è opzionale: la selezione delle righe è già applicata dall'elenco.
    anno_testata = str(anno if anno is not None else '').strip()
    if not anno_testata or anno_testata.casefold() == 'tutti':
        anno_testata = 'Tutti'
    detail = f'Filtro stato: {filtro} | Anno fascicolo: {anno_testata} | Ricerca (OR): {ricerca or "nessuna"} | Risultati: {len(records)}'
    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont('Helvetica', 8)
        canvas.drawRightString(landscape(A4)[0]-14*mm, 8*mm, f'Pagina {document.page}')
        canvas.restoreState()
    doc.build([Paragraph('Elenco attività commerciali', heading), Spacer(1, 4*mm),
               Paragraph('Data di stampa: ' + escape(data_stampa), styles['Normal']), Spacer(1, 2*mm),
               Paragraph(escape(detail), styles['Normal']), Spacer(1, 5*mm), table],
              onFirstPage=footer, onLaterPages=footer)
    return target


def stampa_scheda(user_id, item_id, destinazione=None):
    """Scheda compatta A4 e tutti i documenti del fascicolo in un unico PDF."""
    from tempfile import TemporaryDirectory
    from attivita import dettaglio
    from attivita_provvedimenti import elenco, allegati, scarica, intestazione
    from allegati_pdf import unisci_scheda
    record=dettaglio(user_id,item_id)
    provvedimenti=elenco(user_id,item_id)
    target=Path(destinazione).expanduser() if destinazione else __import__('output_settings').export_path('scheda_attivita','pdf')
    target.parent.mkdir(parents=True,exist_ok=True)
    styles=getSampleStyleSheet()
    body=ParagraphStyle('scheda_body',parent=styles['BodyText'],fontSize=9.5,leading=12,spaceAfter=4)
    heading=ParagraphStyle('scheda_sezione',parent=styles['Heading2'],fontSize=12,leading=15,spaceBefore=7,spaceAfter=4,keepWithNext=True)
    title_style=ParagraphStyle('scheda_title',parent=styles['Title'],fontSize=17,leading=20,spaceAfter=6)
    def safe(v):
        return escape(str(v or '—')).replace('\n','<br/>')
    def has(v):
        return bool(str(v or '').strip())
    def pair(label,value):
        return Paragraph('<b>'+safe(label)+':</b> '+safe(value),body)
    story=[Paragraph('Scheda attività commerciale',title_style),
           Paragraph(safe(record['nome']),heading)]
    # Colonne compatte, senza comprimere i campi testuali estesi.
    width=A4[0]-34*mm-12
    def compact(pairs, n=2):
        pairs=[(l,v) for l,v in pairs if has(v)]
        if not pairs: return
        cells=[pair(l,v) for l,v in pairs]
        rows=[cells[i:i+n]+['']*(n-len(cells[i:i+n])) for i in range(0,len(cells),n)]
        t=Table(rows,colWidths=[width/n]*n,hAlign='LEFT',splitInRow=1)
        t.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),
            ('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),8),
            ('TOPPADDING',(0,0),(-1,-1),0),('BOTTOMPADDING',(0,0),(-1,-1),2)]))
        story.append(t)
    compact([('Fascicolo',record['numero_fascicolo']),('Stato',record['stato']),
             ('Data stampa',datetime.now().strftime('%d/%m/%Y %H:%M'))],3)
    def section(title, small, long=()):
        small=[(l,v) for l,v in small if has(v)]
        long=[(l,v) for l,v in long if has(v)]
        if not small and not long: return
        story.append(Paragraph(title,heading))
        compact(small)
        story.extend(pair(l,v) for l,v in long)
    section('Anagrafica',[('Tipologia',record['tipologia']),('P. IVA / C.F.',record['partita_iva_cf']),
                         ('Titolare',record['titolare']),('PEC',record['pec'])],
            [('Indirizzo',record['indirizzo']),('Descrizione',record['descrizione'])])
    section('Inizio attività',[('Data',record['data_inizio']),('Protocollo',record['protocollo_inizio'])],
            [('Riscontro',record['riscontro_inizio'])])
    section('Cessazione',[('Data',record['data_cessazione']),('Protocollo',record['protocollo_cessazione'])],
            [('Riscontro',record['riscontro_cessazione'])])
    section('Altri dati',[],[('Altri dati',record['altri_dati']),('Note',record['note'])])
    section('Note storiche dei provvedimenti',[],[('Note',record['note_provvedimenti'])])
    story.append(Paragraph('Provvedimenti e pratiche',heading))
    if not provvedimenti: story.append(Paragraph('Nessun provvedimento registrato.',body))
    documenti=[]
    for p in provvedimenti:
        story.append(Paragraph(safe(intestazione(p,True)),heading))
        compact([('Numero atto',p.get('numero')),('Stato',p.get('stato')),
                 ('Inizio sospensione',p.get('data_sospensione_inizio')),('Fine sospensione',p.get('data_sospensione_fine'))])
        for label,key in [('Descrizione','descrizione'),('Note','note')]:
            if has(p.get(key)): story.append(pair(label,p[key]))
        files=allegati(user_id,item_id,p['id'])
        if files:
            labels=[]
            for a in files:
                index=len(documenti)+1
                documenti.append((p['id'],a['id'],f'Allegato {index} — {intestazione(p,True)} — {a["nome"]}'))
                labels.append(f'{index}. {a["nome"]}')
            story.append(pair('Allegati in coda', '; '.join(labels)))
    def footer(canvas,doc):
        canvas.saveState()
        canvas.setFont('Helvetica',8)
        canvas.drawRightString(A4[0]-17*mm,8*mm,f'Pagina scheda {doc.page}')
        canvas.restoreState()
    def leggi_file():
        for pid,fid,titolo in documenti:
            nome,raw=scarica(user_id,item_id,pid,fid)
            yield titolo,nome,raw
    with TemporaryDirectory(prefix='.sipa_scheda_',dir=target.parent) as tmp:
        base=Path(tmp)/'scheda.pdf'
        document=SimpleDocTemplate(str(base),pagesize=A4,leftMargin=17*mm,rightMargin=17*mm,
            topMargin=15*mm,bottomMargin=15*mm,title='Scheda attività commerciale')
        document.build(story,onFirstPage=footer,onLaterPages=footer)
        unisci_scheda(base,target,leggi_file())
    return target
