"""Gera docs/artigo-ml/artigo.tex (template LaTeX da SBC) a partir de artigo.html.

O .tex é completo: cole-o no arquivo principal do template SBC (por exemplo, no Overleaf) e
envie a pasta figuras/ junto. As notas (<span class="nota">) viram \\footnote; as chamadas
{{fig:x}}/{{tab:x}} viram \\ref; as citações [Autor Ano] viram \\cite.

    python3 docs/artigo-ml/para_latex.py      # na raiz do repositório
"""

import re
import sys
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "artigo.tex"

# Rótulo da citação no texto -> chave do \bibitem; prefixo da entrada na lista de referências.
REFS = [
    ("Bahl e Padmanabhan 2000", "bahl2000", "Bahl, P."),
    ("Breiman 2001", "breiman2001", "Breiman, L."),
    ("CESAR School 2026", "cesar2026", "CESAR School"),
    ("Faragher e Harle 2015", "faragher2015", "Faragher, R."),
    ("Murata et al. 2019", "murata2019", "Murata, M."),
    ("TrackerApp 2026", "trackerapp2026", "TrackerApp"),
    ("Wichmann e Leyer 2021", "wichmannleyer2021", "Wichmann, J. e Leyer"),
    ("Wichmann 2022", "wichmann2022", "Wichmann, J. (2022)"),
]
CITE = {label: key for label, key, _ in REFS}

# Caracteres que o inputenc/utf8 do pdfLaTeX não conhece.
UNICODE = {
    "\u2212": "$-$", "≤": "$\\leq$", "≥": "$\\geq$", "×": "$\\times$", "±": "$\\pm$",
    "α": "$\\alpha$", "∈": "$\\in$", "→": "$\\rightarrow$", "²": "$^2$", "≈": "$\\approx$",
    "“": "``", "”": "''", "‘": "`", "’": "'", "…": "\\ldots{}", "\u00a0": "~",
}
SPECIAL = {"\\": "\\textbackslash{}", "{": "\\{", "}": "\\}", "%": "\\%", "&": "\\&",
           "#": "\\#", "_": "\\_", "$": "\\$", "^": "\\^{}", "~": "\\textasciitilde{}"}
VOID = {"img", "br", "col", "meta", "link", "hr"}


class Node:
    def __init__(self, tag, attrs):
        self.tag, self.attrs, self.children = tag, dict(attrs), []

    @property
    def cls(self):
        return self.attrs.get("class", "").split()


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root", [])
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        while self.stack[-1].tag != tag:
            self.stack.pop()
        self.stack.pop()

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def escape(text, code=False):
    out = []
    for ch in text:
        if ch in SPECIAL:
            out.append(SPECIAL[ch])
        elif ch in UNICODE:
            out.append(UNICODE[ch])
        else:
            out.append(ch)
        if code and ch in "/_.-":
            out.append("\\allowbreak{}")
    return "".join(out)


def text_of(node):
    return "".join(c if isinstance(c, str) else text_of(c) for c in node.children)


def cites(text):
    """[Autor Ano, Autor Ano] -> \\cite{...}; o resto do texto é escapado."""
    parts = []
    pos = 0
    for m in re.finditer(r"\[([^\[\]]*?\D\d{4}[a-z]?(?:, [^\[\]]*?\D\d{4}[a-z]?)*)\]", text):
        labels = m.group(1).split(", ")
        if not all(label in CITE for label in labels):
            sys.exit(f"Citação sem referência: {m.group(0)}")
        parts.append(escape(text[pos:m.start()]))
        parts.append("\\cite{" + ",".join(CITE[label] for label in labels) + "}")
        pos = m.end()
    parts.append(escape(text[pos:]))
    return "".join(parts)


def plain(text):
    """Texto corrido: marcadores de figura/tabela, citações e espaço fixo antes de unidades."""
    out = []
    pos = 0
    for m in re.finditer(r"\{\{(fig|tab):([\w-]+)\}\}", text):
        out.append(cites(text[pos:m.start()]))
        out.append(f"\\ref{{{m.group(1)}:{m.group(2)}}}")
        pos = m.end()
    out.append(cites(text[pos:]))
    result = "".join(out)
    return re.sub(r"(\d) (m|dB|dBm|s|ms|Hz|kB)\b", r"\1~\2", result)


def inline(node):
    out = []
    for c in node.children:
        if isinstance(c, str):
            out.append(plain(c))
            continue
        inner = inline(c)
        if c.tag in ("i", "em"):
            out.append(f"\\textit{{{inner}}}")
        elif c.tag in ("b", "strong"):
            out.append(f"\\textbf{{{inner}}}")
        elif c.tag == "code":
            out.append("\\texttt{" + escape(text_of(c), code=True) + "}")
        elif c.tag == "sup":
            out.append(f"\\textsuperscript{{{inner}}}")
        elif c.tag == "br":
            out.append("\\\\ ")
        elif c.tag == "a":
            href = c.attrs.get("href", "")
            out.append(f"\\url{{{href}}}" if text_of(c).strip() == href else inner)
        elif c.tag == "span" and "nota" in c.cls:
            out.append(f"\\footnote{{{inner.strip()}}}")
        else:
            out.append(inner)
    return "".join(out)


def strip_number(title):
    return re.sub(r"^\d+(\.\d+)*\.\s*", "", title)


def figure(node):
    key = node.attrs["data-fig"]
    lines = ["\\begin{figure}[ht]", "\\centering"]
    images = [c for c in node.children if isinstance(c, Node) and c.tag == "img"]
    for i, img in enumerate(images):
        width = re.search(r"width:\s*(\d+)%", img.attrs.get("style", ""))
        frac = int(width.group(1)) / 100 if width else 1.0
        sep = "\\\\" if i < len(images) - 1 else ""
        lines.append(f"\\includegraphics[width={frac:.2f}\\textwidth]{{{img.attrs['src']}}}{sep}")
    cap = next(c for c in node.children if isinstance(c, Node) and c.tag == "figcaption")
    caption = re.sub(r"^Figura \\ref\{fig:[\w-]+\}\.\s*", "", inline(cap).strip())
    lines += [f"\\caption{{{caption}}}", f"\\label{{fig:{key}}}", "\\end{figure}"]
    return "\n".join(lines)


def table(caption_node, node):
    key = caption_node.attrs["data-tab"]
    caption = re.sub(r"^Tabela \\ref\{tab:[\w-]+\}\.\s*", "", inline(caption_node).strip())
    rows = [c for c in node.children if isinstance(c, Node) and c.tag == "tr"]
    cols = [c for c in node.children if isinstance(c, Node) and c.tag == "colgroup"]
    header = [c for c in rows[0].children if isinstance(c, Node)]
    if cols:
        widths = [re.search(r"(\d+)%", c.attrs["style"]).group(1)
                  for c in cols[0].children if isinstance(c, Node)]
        spec = "".join(f"p{{{int(w) / 100 - 0.025:.3f}\\textwidth}}" for w in widths)
    else:
        spec = "".join("r" if "num" in h.cls else "l" for h in header)
    small = bool(cols) or len(header) > 6
    lines = ["\\begin{table}[ht]", "\\centering", f"\\caption{{{caption}}}", f"\\label{{tab:{key}}}"]
    if small:
        lines.append("\\small")
    lines += [f"\\begin{{tabular}}{{{spec}}}", "\\hline"]
    for i, row in enumerate(rows):
        cells = [inline(c).strip() for c in row.children if isinstance(c, Node)]
        lines.append(" & ".join(cells) + " \\\\")
        if i == 0:
            lines.append("\\hline")
    lines += ["\\hline", "\\end{tabular}", "\\end{table}"]
    return "\n".join(lines)


def bibliography(node):
    lines = ["\\begin{thebibliography}{}"]
    for p in (c for c in node.children if isinstance(c, Node) and c.tag == "p"):
        text = text_of(p)
        match = next(((label, key) for label, key, prefix in REFS if text.startswith(prefix)), None)
        if match is None:
            sys.exit(f"Referência sem chave: {text[:60]}")
        lines.append(f"\\bibitem[{escape(match[0])}]{{{match[1]}}}\n{inline(p).strip()}\n")
    lines.append("\\end{thebibliography}")
    return "\n".join(lines)


def body(nodes):
    out = []
    pending_caption = None
    for n in nodes:
        if isinstance(n, str):
            continue
        if n.tag == "h2":
            title = text_of(n).strip()
            if title != "Referências":
                out.append(f"\\section{{{strip_number(inline(n).strip())}}}")
        elif n.tag == "h3":
            out.append(f"\\subsection{{{strip_number(inline(n).strip())}}}")
        elif n.tag == "p" and "tcap" in n.cls:
            pending_caption = n
        elif n.tag == "table":
            out.append(table(pending_caption, n))
            pending_caption = None
        elif n.tag == "p":
            out.append(inline(n).strip())
        elif n.tag == "ul":
            items = [f"\\item {inline(li).strip()}" for li in n.children if isinstance(li, Node)]
            out.append("\\begin{itemize}\n" + "\n".join(items) + "\n\\end{itemize}")
        elif n.tag == "figure":
            out.append(figure(n))
        elif n.tag == "div" and "refs" in n.cls:
            out.append(bibliography(n))
        elif n.tag == "div":
            out.append(body(n.children))
    return "\n\n".join(out)


def main():
    tree = Tree()
    tree.feed((HERE / "artigo.html").read_text(encoding="utf-8"))
    html = next(c for c in tree.root.children if isinstance(c, Node) and c.tag == "html")
    page = next(c for c in html.children if isinstance(c, Node) and c.tag == "body")
    nodes = [c for c in page.children if isinstance(c, Node)]

    title = next(n for n in nodes if n.tag == "h1")
    authors = next(n for n in nodes if "autores" in n.cls)
    affiliation = next(n for n in nodes if "afiliacao" in n.cls)
    emails = next(n for n in nodes if "emails" in n.cls)
    summary = next(n for n in nodes if "resumo" in n.cls)
    abstract, resumo = [inline(p).strip() for p in summary.children if isinstance(p, Node)]
    abstract = re.sub(r"^\\textbf\{Abstract\.\}\s*", "", abstract)
    resumo = re.sub(r"^\\textbf\{Resumo\.\}\s*", "", resumo)
    rest = [n for n in nodes if n not in (title, authors, affiliation, emails, summary)]

    email_list = ", ".join(e.strip() for e in " ".join(text_of(emails).split()).split(","))
    tex = f"""% Artigo de Aprendizado de Máquina do BluePoint no template LaTeX da SBC.
% Gerado por docs/artigo-ml/para_latex.py a partir de docs/artigo-ml/artigo.html; edite o HTML
% e gere de novo. Para usar: no template SBC (sbc-template.sty), substitua todo o conteúdo do
% arquivo .tex principal por este e envie a pasta figuras/ para o projeto.

\\documentclass[12pt]{{article}}

\\usepackage{{sbc-template}}
\\usepackage{{graphicx,url}}
\\usepackage[utf8]{{inputenc}}
\\usepackage[T1]{{fontenc}}
\\usepackage[brazil]{{babel}}

\\sloppy

% Palavras em inglês que a hifenização em português dividiria mal.
\\hyphenation{{bea-con bea-cons finger-print-ing data-set pipe-line dash-board re-play}}

\\title{{{inline(title).strip()}}}

\\author{{{inline(authors).strip()}}}

\\address{{{inline(affiliation).strip().replace("–", "--")}
  \\email{{{escape(email_list)}}}
}}

\\begin{{document}}

\\maketitle

\\begin{{abstract}}
{abstract}
\\end{{abstract}}

\\begin{{resumo}}
{resumo}
\\end{{resumo}}

{body(rest)}

\\end{{document}}
"""
    check(tex)
    OUT.write_text(tex, encoding="utf-8")
    print(f"{OUT} ({len(tex.split())} palavras)")


def check(tex):
    """Conferências baratas, já que não há LaTeX instalado para compilar aqui."""
    depth = 0
    for i, ch in enumerate(tex):
        if ch in "{}" and tex[i - 1] != "\\":
            depth += 1 if ch == "{" else -1
            if depth < 0:
                sys.exit(f"Chave fechada sem abrir perto de: {tex[max(0, i - 60):i + 1]!r}")
    if depth:
        sys.exit("Chaves desbalanceadas no .tex")
    begins = re.findall(r"\\begin\{(\w+)\}", tex)
    ends = re.findall(r"\\end\{(\w+)\}", tex)
    if sorted(begins) != sorted(ends):
        sys.exit("\\begin/\\end desbalanceados")
    body_text = re.sub(r"\\url\{[^}]*\}", "", tex)
    body_text = "\n".join(l for l in body_text.splitlines() if not l.startswith("%"))
    raw = re.findall(r"(?<!\\)[%#_]", body_text)
    if raw:
        sys.exit(f"Caracteres especiais sem escape: {set(raw)}")
    unknown = {ch for ch in tex if ord(ch) > 0xFF and ch not in "–—"}
    if unknown:
        sys.exit(f"Caracteres que o pdfLaTeX não conhece: {unknown}")
    for key in re.findall(r"\\ref\{([^}]+)\}", tex):
        if f"\\label{{{key}}}" not in tex:
            sys.exit(f"\\ref sem \\label: {key}")
    if tex.count("$") % 2:
        sys.exit("$ desbalanceado")


if __name__ == "__main__":
    main()
