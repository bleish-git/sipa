"""Report PDF degli spondisti secondo i filtri attivi."""
from datetime import datetime
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from output_settings import export_path

def stampa_pdf(records, ricerca='', anno='', destinazione=None):
    target=destinazione or export_path('spondisti','pdf')
    styles=getSampleStyleSheet()
    small=ParagraphStyle('cella',parent=styles['BodyText'],fontSize=8,leading=10)
    def cell(x): return Paragraph(escape(str(x if x is not None else '')),small)
    rows=[[cell(x) for x in ('Cognome e nome','P. IVA','Codice fiscale','Residenza','Note','Presenze','Pagate')]]
    for r in records:
        rows.append([cell(x) for x in (r['cognome']+' '+r['nome'],r['partita_iva'],r['codice_fiscale'], ' – '.join(filter(None,[r['comune'],r['indirizzo']])),r['note'],r['presenze_totali'],r['presenze_pagate'])])
    rows.append([cell('TOTALI'), '', '', '', '',cell(sum(r['presenze_totali'] for r in records)),cell(sum(r['presenze_pagate'] for r in records))])
    table=Table(rows,colWidths=[44*mm,28*mm,35*mm,55*mm,60*mm,20*mm,20*mm],repeatRows=1)
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e9eff5')),('GRID',(0,0),(-1,-1),.3,colors.grey),('VALIGN',(0,0),(-1,-1),'TOP'),('BACKGROUND',(0,-1),(-1,-1),colors.HexColor('#e9eff5'))]))
    doc=SimpleDocTemplate(str(target),pagesize=landscape(A4),leftMargin=14*mm,rightMargin=14*mm,topMargin=14*mm,bottomMargin=14*mm)
    def footer(c,d): c.setFont('Helvetica',8);c.drawRightString(landscape(A4)[0]-14*mm,7*mm,f'Pagina {d.page}')
    doc.build([Paragraph('SIPA – Report spondisti',styles['Title']),Paragraph(escape(f'Anno: {anno.strip() or "Tutti"} | Ricerca: {ricerca or "Nessuna"} | Spondisti: {len(records)} | Stampa: {datetime.now():%d/%m/%Y %H:%M}'),styles['Normal']),Spacer(1,4*mm),Paragraph('Pagate: presenze con versamenti documentati a saldo dell’importo dovuto.',styles['Normal']),Spacer(1,4*mm),table],onFirstPage=footer,onLaterPages=footer)
    return target
