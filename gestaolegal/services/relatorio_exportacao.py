"""Relatório tabular em XLSX e PDF: um cabeçalho e uma linha por registro."""

from io import BytesIO
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font

Valor = str | int | None
# Fonte Unicode embutida: as nativas do PDF só têm latin-1 (licença na pasta).
FONTES = Path(__file__).resolve().parent.parent / "fontes"


def para_xlsx(colunas: list[str], linhas: list[list[Valor]], larguras: list[int]) -> bytes:
    livro = Workbook(write_only=True)
    planilha = livro.create_sheet("Relatório")
    for i, largura in enumerate(larguras):
        planilha.column_dimensions[chr(ord("A") + i)].width = largura
    planilha.freeze_panes = "A2"
    negrito = Font(bold=True)

    def celula(valor: Valor, cabecalho: bool = False) -> WriteOnlyCell:
        if isinstance(valor, str):
            valor = ILLEGAL_CHARACTERS_RE.sub("", valor)
        c = WriteOnlyCell(planilha, value=valor)
        if isinstance(valor, str):
            # Texto que começa com "=" é dado, não fórmula (nome digitado pelo usuário).
            c.data_type = "s"
        if cabecalho:
            c.font = negrito
        return c

    planilha.append([celula(c, True) for c in colunas])
    for linha in linhas:
        planilha.append([celula(v) for v in linha])
    saida = BytesIO()
    livro.save(saida)
    return saida.getvalue()


def _texto(valor: Valor) -> str:
    return "" if valor is None else str(valor)


def para_pdf(
    titulo: str,
    subtitulo: str,
    colunas: list[str],
    linhas: list[list[Valor]],
    larguras: list[int],
) -> bytes:
    pdf = FPDF(orientation="L", format="A4")
    pdf.set_margins(8, 8)
    pdf.set_auto_page_break(True, margin=10)
    pdf.set_title(titulo)
    pdf.add_font("DejaVu", "", FONTES / "DejaVuSansCondensed.ttf")
    pdf.add_font("DejaVu", "B", FONTES / "DejaVuSansCondensed-Bold.ttf")
    pdf.add_page()
    pdf.set_font("DejaVu", "B", 12)
    pdf.cell(text=titulo, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("DejaVu", size=8)
    pdf.cell(text=subtitulo, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_font("DejaVu", size=7)
    with pdf.table(
        col_widths=larguras,
        headings_style=FontFace(emphasis="BOLD", fill_color=(230, 230, 230)),
        line_height=3.5,
        text_align="LEFT",
        repeat_headings=1,
    ) as tabela:
        for linha in [colunas, *linhas]:
            tabela.row([_texto(v) for v in linha])
    return bytes(pdf.output())
