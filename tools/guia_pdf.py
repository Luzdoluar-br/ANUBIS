"""Ajudantes para gerar os guias em PDF dos ecossistemas (ANÚBIS, SONHE, VULPUS): capa, sumário automático, texto, listas, tabelas e extração dos comandos direto do código.
Os guias usam os fatos do próprio repositório (docstrings, descrições dos comandos), para não ficarem desatualizados em silêncio."""
from __future__ import annotations

import ast
import re
import unicodedata
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, Frame, KeepTogether, PageBreak, PageTemplate, Paragraph, Preformatted, Spacer, Table, TableStyle
from reportlab.platypus.tableofcontents import TableOfContents

_FONTES = Path(r"C:\Windows\Fonts")
FONTE, NEGRITO, MONO = "Helvetica", "Helvetica-Bold", "Courier"
try:  # Arial/Consolas têm acentos completos; sem elas o Helvetica padrão já cobre o português
    pdfmetrics.registerFont(TTFont("Guia", str(_FONTES / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("Guia-B", str(_FONTES / "arialbd.ttf")))
    pdfmetrics.registerFont(TTFont("Guia-I", str(_FONTES / "ariali.ttf")))
    pdfmetrics.registerFont(TTFont("Guia-BI", str(_FONTES / "arialbi.ttf")))
    pdfmetrics.registerFontFamily("Guia", normal="Guia", bold="Guia-B", italic="Guia-I", boldItalic="Guia-BI")
    pdfmetrics.registerFont(TTFont("Guia-M", str(_FONTES / "consola.ttf")))
    FONTE, NEGRITO, MONO = "Guia", "Guia-B", "Guia-M"
except Exception:  # pragma: no cover - máquina sem as fontes
    pass

_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u3000-\u303F\u02f3\u2e0c\u2e0d]")


def limpar(texto: str) -> str:
    """Tira emojis e letras decorativas (𝗗 𝗘 𝗦 → D E S) que as fontes do PDF não desenham; mantém acentos e pontuação comum."""
    t = unicodedata.normalize("NFKC", str(texto))
    t = _EMOJI.sub("", t)
    t = "".join(c for c in t if ord(c) < 0x2600 or c in "•·–—…“”‘’«»")
    return re.sub(r"[ \t]{2,}", " ", t).strip()


def _esc(t: str) -> str:
    return limpar(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _inline(t: str) -> str:
    """**negrito** e `código` dentro do texto."""
    t = _esc(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return re.sub(r"`(.+?)`", rf'<font face="{MONO}" size="9" color="#7a2e00">\1</font>', t)


class Guia:
    def __init__(self, arquivo: str | Path, titulo: str, subtitulo: str, cor: str, cor_escura: str, resumo: str) -> None:
        self.arquivo, self.titulo, self.subtitulo, self.resumo = str(arquivo), limpar(titulo), limpar(subtitulo), limpar(resumo)
        self.cor, self.escura = colors.HexColor(cor), colors.HexColor(cor_escura)
        base = dict(fontName=FONTE, textColor=colors.HexColor("#222222"))
        self.est = {
            "p": ParagraphStyle("p", fontSize=10.5, leading=15, spaceAfter=7, alignment=TA_LEFT, **base),
            "h1": ParagraphStyle("h1", fontName=NEGRITO, fontSize=20, leading=24, spaceBefore=4, spaceAfter=10, textColor=self.escura),
            "h2": ParagraphStyle("h2", fontName=NEGRITO, fontSize=13.5, leading=17, spaceBefore=10, spaceAfter=5, textColor=self.escura),
            "li": ParagraphStyle("li", fontSize=10.5, leading=14.5, leftIndent=14, bulletIndent=2, spaceAfter=3, **base),
            "cel": ParagraphStyle("cel", fontSize=9, leading=12, **base),
            "celb": ParagraphStyle("celb", fontName=NEGRITO, fontSize=9, leading=12, textColor=colors.white),
            "box": ParagraphStyle("box", fontSize=10, leading=14, leftIndent=8, rightIndent=8, **base),
            "capa_t": ParagraphStyle("ct", fontName=NEGRITO, fontSize=34, leading=40, textColor=colors.white),
            "capa_s": ParagraphStyle("cs", fontName=FONTE, fontSize=15, leading=20, textColor=colors.white),
            "capa_r": ParagraphStyle("cr", fontName=FONTE, fontSize=11, leading=16, textColor=colors.HexColor("#333333")),
        }
        self.itens: list = []
        self._n = 0

    # ---- conteúdo
    def cap(self, texto: str) -> None:
        """Capítulo: começa em página nova e entra no sumário."""
        self.itens.append(PageBreak())
        self._n += 1
        p = Paragraph(f"{self._n}. {_esc(texto)}", self.est["h1"])
        p._toc = (0, f"{self._n}. {limpar(texto)}")  # type: ignore[attr-defined]
        self.itens.append(p)

    def sec(self, texto: str) -> None:
        p = Paragraph(_esc(texto), self.est["h2"])
        p._toc = (1, limpar(texto))  # type: ignore[attr-defined]
        self.itens.append(p)

    def p(self, texto: str) -> None:
        self.itens.append(Paragraph(_inline(texto), self.est["p"]))

    def bullets(self, linhas: list[str]) -> None:
        for linha in linhas:
            self.itens.append(Paragraph(_inline(linha), self.est["li"], bulletText="•"))
        self.itens.append(Spacer(1, 4))

    def destaque(self, texto: str, rotulo: str = "") -> None:
        corpo = Paragraph((f"<b>{_esc(rotulo)}</b> " if rotulo else "") + _inline(texto), self.est["box"])
        t = Table([[corpo]], colWidths=[16.4 * cm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff6e5")), ("LINEBEFORE", (0, 0), (0, -1), 3, self.cor),
                               ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
        self.itens += [t, Spacer(1, 8)]

    def codigo(self, texto: str) -> None:
        pre = Preformatted(texto.strip("\n"), ParagraphStyle("cod", fontName=MONO, fontSize=8.6, leading=11.2, textColor=colors.HexColor("#1b1b1b")))
        t = Table([[pre]], colWidths=[16.4 * cm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f1f1f4")), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
        self.itens += [t, Spacer(1, 8)]

    def tabela(self, cabecalho: list[str], linhas: list[list[str]], larguras: list[float] | None = None) -> None:
        dados = [[Paragraph(_esc(c), self.est["celb"]) for c in cabecalho]] + [[Paragraph(_inline(str(c)), self.est["cel"]) for c in linha] for linha in linhas]
        larguras = larguras or [16.4 * cm / len(cabecalho)] * len(cabecalho)
        t = Table(dados, colWidths=[w * cm for w in larguras] if larguras and larguras[0] < 40 else larguras, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), self.escura), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f4ef")]),
                               ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cfcac0")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        self.itens += [t, Spacer(1, 9)]

    def quebra(self) -> None:
        self.itens.append(PageBreak())

    # ---- saída
    def salvar(self) -> Path:
        def rodape(canvas, doc):  # noqa: ANN001
            canvas.saveState()
            canvas.setFont(FONTE, 8)
            canvas.setFillColor(colors.HexColor("#777777"))
            canvas.drawString(2 * cm, 1.2 * cm, self.titulo)
            canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"página {doc.page}")
            canvas.restoreState()

        def capa(canvas, doc):  # noqa: ANN001
            canvas.saveState()
            canvas.setFillColor(self.escura)
            canvas.rect(0, A4[1] * 0.46, A4[0], A4[1] * 0.54, stroke=0, fill=1)
            canvas.setFillColor(self.cor)
            canvas.rect(0, A4[1] * 0.46 - 0.35 * cm, A4[0], 0.35 * cm, stroke=0, fill=1)
            canvas.restoreState()

        class Doc(BaseDocTemplate):
            def afterFlowable(self, f):  # noqa: ANN001, N802
                dados = getattr(f, "_toc", None)
                if dados:
                    self.notify("TOCEntry", (dados[0], dados[1], self.page))

        doc = Doc(self.arquivo, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm, title=self.titulo, author="Guia gerado a partir do repositório")
        quadro = Frame(2 * cm, 2 * cm, A4[0] - 4 * cm, A4[1] - 4 * cm, id="n")
        quadro_capa = Frame(2 * cm, 2 * cm, A4[0] - 4 * cm, A4[1] - 4 * cm, id="c")
        doc.addPageTemplates([PageTemplate(id="capa", frames=[quadro_capa], onPage=capa, autoNextPageTemplate="corpo"), PageTemplate(id="corpo", frames=[quadro], onPage=rodape)])
        toc = TableOfContents()
        toc.levelStyles = [ParagraphStyle("t0", fontName=NEGRITO, fontSize=11.5, leading=17, leftIndent=0, textColor=self.escura),
                           ParagraphStyle("t1", fontName=FONTE, fontSize=9.5, leading=13, leftIndent=16, textColor=colors.HexColor("#444444"))]
        abertura = [Spacer(1, 5.2 * cm), Paragraph(_esc(self.titulo), self.est["capa_t"]), Spacer(1, 10), Paragraph(_esc(self.subtitulo), self.est["capa_s"]),
                    Spacer(1, 7.6 * cm), Paragraph(_inline(self.resumo), self.est["capa_r"]), PageBreak(),
                    Paragraph("Sumário", self.est["h1"]), toc]
        doc.multiBuild(abertura + self.itens)
        return Path(self.arquivo)


# ---------------------------------------------------------------------------------------------------- extração do código
def _texto(no: ast.AST | None) -> str | None:
    return no.value if isinstance(no, ast.Constant) and isinstance(no.value, str) else None


def resumo_modulo(caminho: Path, limite: int = 330) -> str:
    """Primeiro parágrafo do docstring do módulo (a explicação que o autor deixou no próprio código)."""
    try:
        doc = ast.get_docstring(ast.parse(caminho.read_text(encoding="utf-8")))
    except (SyntaxError, OSError):
        return ""
    if not doc:
        return ""
    primeiro = re.split(r"\n\s*\n", doc.strip())[0].replace("\n", " ")
    primeiro = re.sub(r"\s{2,}", " ", primeiro)
    return primeiro if len(primeiro) <= limite else primeiro[: limite - 1].rsplit(" ", 1)[0] + "…"


def comandos_do_modulo(caminho: Path) -> list[tuple[str, str]]:
    """Lista (comando, descrição) de um módulo discord.py: `@app_commands.command`, `Group` e subcomandos `@grupo.command`."""
    try:
        arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    except (SyntaxError, OSError):
        return []
    grupos: dict[str, str] = {}
    for no in ast.walk(arvore):
        if isinstance(no, ast.Assign) and isinstance(no.value, ast.Call) and getattr(no.value.func, "attr", "") == "Group":
            nome = next((_texto(k.value) for k in no.value.keywords if k.arg == "name"), None)
            for alvo in no.targets:
                if isinstance(alvo, ast.Name) and nome:
                    grupos[alvo.id] = nome
    saida: list[tuple[str, str]] = []
    for no in ast.walk(arvore):
        if not isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in no.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "command"):
                continue
            nome = next((_texto(k.value) for k in dec.keywords if k.arg == "name"), None) or no.name.replace("_", "-")
            desc = next((_texto(k.value) for k in dec.keywords if k.arg == "description"), None) or ""
            dono = dec.func.value
            prefixo = grupos.get(dono.id, "") if isinstance(dono, ast.Name) else ""
            saida.append((("/" + (prefixo + " " if prefixo else "") + nome).strip(), desc))
    return sorted(set(saida))


def mapa_de_modulos(pasta: Path, ignorar: tuple[str, ...] = ("__init__",)) -> list[tuple[str, str, list[tuple[str, str]]]]:
    """[(nome do módulo, resumo, comandos)] de todos os .py de uma pasta."""
    return [(a.stem, resumo_modulo(a), comandos_do_modulo(a)) for a in sorted(pasta.glob("*.py")) if a.stem not in ignorar]
