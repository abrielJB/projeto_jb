from io import BytesIO
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

LARANJA = "EB6832"
LIMITE_PDF = 500


def _tabelas(r):
    """(título, cabeçalho, linhas), iguais no Excel e no PDF."""
    t = [("Resumo", ["Indicador", "Valor"], [list(x) for x in r["resumo"]]),
         ("Etapas", ["Etapa", "Chegaram", "Já saíram", "Avançaram", "Conversão"],
          [[e["nome"], e["chegaram"], e["sairam"], e["avancaram"], "–" if e["taxa"] is None else f"{e['taxa']}%"] for e in r["etapas"]]),
         ("Motivos", ["Situação", "Motivo", "Quantidade"], [list(m.values()) for m in r["motivos"]]),
         ("Vagas", ["Cargo", "Unidade", "Situação", "Aberta em", "Posições", "Em processo", "Contratados", "Reprovados", "Desistências"],
          [[v["cargo"], v["unidade"], v["situacao"], v["aberta_em"], v["posicoes"], v["em_processo"], v["contratado"],
            v["reprovado"], v["desistiu"]] for v in r["vagas"]])]
    if r["candidatos"] is not None:
        t.append(("Candidatos", ["Nome", "Vaga", "Unidade", "Origem", "Responsável", "Etapa", "Situação", "Motivo", "Inscrito em", "Encerrado em", "Dias"],
                  [list(c.values()) for c in r["candidatos"]]))
    return t


def _periodo(r):
    return f"Período: {r['de']:%d/%m/%Y} a {r['ate']:%d/%m/%Y}"


def excel(r, aviso=None):
    livro = Workbook()
    livro.remove(livro.active)
    for titulo, cabecalho, linhas in _tabelas(r):
        aba = livro.create_sheet(titulo)
        inicio = 1
        if titulo == "Resumo":
            aba["A1"], aba["A2"] = "JB Proteção Patrimonial: recrutamento", _periodo(r)
            aba["A1"].font, aba["A3"] = Font(bold=True, size=14), aviso
            inicio = 5
        for i, linha in enumerate([cabecalho, *linhas]):
            for j, valor in enumerate(linha, 1):
                cel = aba.cell(inicio + i, j, valor)
                if isinstance(valor, str):
                    cel.data_type = "s"  # texto digitado nunca vira fórmula
                elif hasattr(valor, "strftime"):
                    cel.number_format = "dd/mm/yyyy"
                if i == 0:
                    cel.font, cel.fill = Font(bold=True), PatternFill("solid", fgColor=LARANJA)
        for j in range(len(cabecalho)):
            largura = max(len(str(x[j] if x[j] is not None else "")) for x in [cabecalho, *linhas])
            aba.column_dimensions[get_column_letter(j + 1)].width = min(max(largura, 10) + 3, 45)
        aba.freeze_panes = aba.cell(inicio + 1, 1)
        if titulo != "Resumo" and linhas:
            aba.auto_filter.ref = f"A1:{get_column_letter(len(cabecalho))}{len(linhas) + 1}"
    saida = BytesIO()
    livro.save(saida)
    return saida.getvalue()


def pdf(r, aviso=None):
    estilos = getSampleStyleSheet()
    normal = estilos["BodyText"]
    normal.fontSize, normal.leading = 8.5, 10.5

    def texto(v):
        return Paragraph(escape("" if v is None else v.strftime("%d/%m/%Y") if hasattr(v, "strftime") else str(v)), normal)

    partes = [Paragraph("JB Proteção Patrimonial: recrutamento", estilos["Title"]), Paragraph(_periodo(r), normal)]
    if aviso:
        partes.append(Paragraph(f"<b>{escape(aviso)}</b>", normal))
    largura = landscape(A4)[0] - 30 * mm
    for titulo, cabecalho, linhas in _tabelas(r):
        partes += [Spacer(1, 5 * mm), Paragraph(titulo, estilos["Heading2"])]
        if len(linhas) > LIMITE_PDF:
            partes.append(Paragraph(f"Mostrando {LIMITE_PDF} de {len(linhas)} linhas. A lista completa está no Excel.", normal))
        if not linhas:
            partes.append(Paragraph("Nenhum registro.", normal))
            continue
        total = largura if len(cabecalho) > 5 else largura / 2
        t = Table([[texto(x) for x in linha] for linha in [cabecalho, *linhas[:LIMITE_PDF]]], repeatRows=1, hAlign="LEFT",
                  colWidths=[total / len(cabecalho)] * len(cabecalho))
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F9D5C6")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LINEBELOW", (0, 0), (-1, -1), .4, colors.HexColor("#CCCCCC"))]))
        partes.append(t)

    def rodape(tela, doc):
        tela.setFont("Helvetica", 8)
        tela.drawRightString(landscape(A4)[0] - 15 * mm, 8 * mm, f"Página {doc.page}")

    saida = BytesIO()
    SimpleDocTemplate(saida, pagesize=landscape(A4), title="Recrutamento JB", leftMargin=15 * mm, rightMargin=15 * mm,
                      topMargin=12 * mm, bottomMargin=15 * mm).build(partes, onFirstPage=rodape, onLaterPages=rodape)
    return saida.getvalue()
