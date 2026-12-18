"""Relatório tabular em XLSX e PDF: um cabeçalho e uma linha por registro."""

from functools import cache
from io import BytesIO
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace
from fontTools.ttLib import TTFont
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font

Valor = str | int | None
# Fonte Unicode embutida: as nativas do PDF só têm latin-1 (licença na pasta).
FONTES = Path(__file__).resolve().parent.parent / "fontes"


def para_xlsx(colunas: list[str], linhas: list[list[Valor]], larguras: list[int]) -> bytes:
    livro = Workbook(write_only=True)
    planilha = livro.create_sheet("Relatório")
    for i, largura in enumerate(larguras):
        planilha.column_dimensions[chr(ord("A") + i)].width = largura
    planilha.freeze_panes = "A2"
    # Impressão: paisagem, todas as colunas na largura da página, cabeçalho em cada uma.
    planilha.page_setup.orientation = "landscape"
    planilha.page_setup.paperSize = 9  # A4
    planilha.page_setup.fitToWidth = 1
    planilha.page_setup.fitToHeight = 0
    planilha.sheet_properties.pageSetUpPr.fitToPage = True
    planilha.print_title_rows = "1:1"
    negrito = Font(bold=True)
    # Listas ("; ") quebram dentro da célula em vez de invadir a vizinha.
    quebra = Alignment(wrap_text=True, vertical="top")

    def celula(valor: Valor, cabecalho: bool = False) -> WriteOnlyCell:
        if isinstance(valor, str):
            valor = ILLEGAL_CHARACTERS_RE.sub("", valor)
        c = WriteOnlyCell(planilha, value=valor)
        if isinstance(valor, str):
            # Texto que começa com "=" é dado, não fórmula (nome digitado pelo usuário).
            c.data_type = "s"
        if cabecalho:
            c.font = negrito
        c.alignment = quebra
        return c

    planilha.append([celula(c, True) for c in colunas])
    for linha in linhas:
        planilha.append([celula(v) for v in linha])
    saida = BytesIO()
    livro.save(saida)
    return saida.getvalue()


# Caractere sem glifo na fonte sai assim, em vez de sumir da célula.
MARCADOR = "□"
AVISO_GLIFOS = (
    f"Caracteres que esta fonte não exibe aparecem como {MARCADOR}. "
    "O XLSX traz o texto completo."
)
ALTURA_LINHA = 3.5
# Linhas de texto por célula: acima disso a célula continua na linha seguinte da
# tabela. A fpdf2 não divide uma linha entre páginas e recusa a que não cabe.
LINHAS_POR_CELULA = 45


@cache
def _glifos() -> frozenset[int]:
    return frozenset(TTFont(FONTES / "DejaVuSansCondensed.ttf")["cmap"].getBestCmap())


def _exibivel(valor: Valor) -> tuple[str, bool]:
    """Texto com MARCADOR no lugar do que a fonte não tem, e se houve troca."""
    texto = "" if valor is None else str(valor)
    glifos = _glifos()
    if all(ord(c) in glifos or c == "\n" for c in texto):
        return texto, False
    return "".join(c if ord(c) in glifos or c == "\n" else MARCADOR for c in texto), True


class _PDF(FPDF):
    aviso = ""

    def footer(self):
        if self.aviso:
            self.set_y(-8)
            self.set_font("DejaVu", size=6)
            self.cell(text=self.aviso)


def _pedacos(pdf: FPDF, texto: str, largura: float) -> list[str]:
    """A célula em pedaços de até LINHAS_POR_CELULA linhas."""
    # Cada linha gasta ao menos um caractere ou uma quebra: texto mais curto que o
    # limite nunca passa dele, com ou sem quebras. O resto é medido.
    if len(texto) < LINHAS_POR_CELULA:
        return [texto]
    # Medida um pouco mais estreita que a coluna: a célula da tabela tem margem interna.
    linhas = pdf.multi_cell(largura - 2, ALTURA_LINHA, texto, dry_run=True, output="LINES")
    return [
        "\n".join(linhas[i : i + LINHAS_POR_CELULA])
        for i in range(0, max(len(linhas), 1), LINHAS_POR_CELULA)
    ]


def para_pdf(
    titulo: str,
    subtitulo: str,
    colunas: list[str],
    linhas: list[list[Valor]],
    larguras: list[int],
) -> bytes:
    """Tabela A4 deitada; a primeira coluna identifica o registro nas continuações."""
    exibiveis = [[_exibivel(v) for v in linha] for linha in linhas]
    pdf = _PDF(orientation="L", format="A4")
    pdf.aviso = AVISO_GLIFOS if any(t for linha in exibiveis for _, t in linha) else ""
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
        line_height=ALTURA_LINHA,
        text_align="LEFT",
        repeat_headings=1,
    ) as tabela:
        tabela.row(colunas)
        for linha in exibiveis:
            pedacos = [_pedacos(pdf, texto, w) for (texto, _), w in zip(linha, larguras)]
            for i in range(max(map(len, pedacos))):
                celulas = [p[i] if i < len(p) else "" for p in pedacos]
                if i:
                    celulas[0] = f"{linha[0][0]} (cont.)"
                tabela.row(celulas)
    return bytes(pdf.output())
