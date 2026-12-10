"""Gera docs/Projeto_ML_Grupo4.pdf (artigo de Aprendizado de Máquina, template SBC) a partir
de artigo.html.

Numera figuras e tabelas pela ordem em que aparecem (<figure data-fig="chave">, <p class="tcap"
data-tab="chave">) e troca {{fig:chave}} / {{tab:chave}} pelo número. Depois imprime com o
Chrome em modo headless, sem cabeçalho nem rodapé, como pede o template. No macOS, se o Chrome
não estiver disponível ou falhar (ou com RENDERER=webkit), usa o WebKit do sistema
(html2pdf.swift, compilado com swiftc na primeira execução).

    python3 docs/artigo-ml/build.py            # na raiz do repositório
    CHROME=/caminho/do/chrome python3 docs/artigo-ml/build.py
    OUT_PDF=/tmp/rascunho.pdf python3 docs/artigo-ml/build.py   # sem sobrescrever o PDF entregue
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
OUT = Path(os.environ.get("OUT_PDF", HERE.parent / "Projeto_ML_Grupo4.pdf")).resolve()

CHROME_CANDIDATES = [
    os.environ.get("CHROME", ""),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
]


def print_chrome(html_path: Path) -> bool:
    chrome = next((c for c in CHROME_CANDIDATES if c and Path(c).exists()), None)
    if chrome is None:
        return False
    result = subprocess.run(
        [
            chrome,
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            "--allow-file-access-from-files",
            f"--print-to-pdf={OUT}",
            html_path.as_uri(),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=120,
    )
    return result.returncode == 0 and OUT.exists()


def print_webkit(html_path: Path) -> None:
    """Alternativa no macOS: imprime com o WebKit do sistema (html2pdf.swift), com as
    mesmas margens do template definidas no NSPrintInfo."""
    # Diretório próprio: o WebKit cria um cache com o nome do executável ao lado dele.
    binary = Path(tempfile.gettempdir()) / "bluepoint-artigo-ml" / "html2pdf"
    binary.parent.mkdir(exist_ok=True)
    source = HERE / "html2pdf.swift"
    if not binary.exists() or binary.stat().st_mtime < source.stat().st_mtime:
        subprocess.run(["swiftc", "-O", str(source), "-o", str(binary)], check=True)
    subprocess.run([str(binary), str(html_path), str(OUT), "3.5", "2.5", "3.0"], check=True, timeout=120)


def notes(source: str) -> str:
    """<span class="nota">texto</span> vira chamada numerada. Chrome e WebKit não fazem nota de
    rodapé; aqui as notas saem no fim do texto, antes das referências. O artigo.tex gerado por
    para_latex.py usa \\footnote, com a nota no pé da página."""
    texts = []

    def mark(match: re.Match) -> str:
        texts.append(match.group(1))
        return f'<sup class="nota">{len(texts)}</sup>'

    source = re.sub(r'<span class="nota">(.*?)</span>', mark, source, flags=re.S)
    if texts:
        block = '<div class="notas">' + "".join(
            f'<p><sup>{i}</sup> {t}</p>' for i, t in enumerate(texts, 1)
        ) + "</div>\n"
        source = source.replace('<div class="refs">', block + '<div class="refs">', 1)
    return source


def number(source: str, kind: str, pattern: str) -> tuple[str, int]:
    keys = []
    for key in re.findall(pattern, source):
        if key in keys:
            sys.exit(f"{kind} duplicada: {key}")
        keys.append(key)
    numbers = {key: str(i) for i, key in enumerate(keys, 1)}

    def replace(match: re.Match) -> str:
        key = match.group(1)
        if key not in numbers:
            sys.exit(f"Referência a {kind} inexistente: {key}")
        return numbers[key]

    return re.sub(r"\{\{" + kind + r":([\w-]+)\}\}", replace, source), len(keys)


def main() -> None:
    source = (HERE / "artigo.html").read_text(encoding="utf-8")
    source = notes(source)
    source, figures = number(source, "fig", r'<figure[^>]*data-fig="([\w-]+)"')
    source, tables = number(source, "tab", r'<p class="tcap"[^>]*data-tab="([\w-]+)"')
    leftover = re.findall(r"\{\{[^}]*\}\}", source)
    if leftover:
        sys.exit(f"Marcadores não resolvidos: {leftover}")
    # Legenda curta fica centralizada; longa, justificada (ver sbc.css).
    # Legenda e tabela ficam juntas na mesma página.
    source = re.sub(r'(<p class="tcap".*?</p>\s*<table.*?</table>)', r'<div class="tabela">\1</div>', source, flags=re.S)
    source = re.sub(r"(<figcaption>)(.*?)(</figcaption>)", r'\1<span class="cap">\2</span>\3', source, flags=re.S)
    source = re.sub(r'(<p class="tcap"[^>]*>)(.*?)(</p>)', r'\1<span class="cap">\2</span>\3', source, flags=re.S)

    # O HTML gerado fica ao lado do original para que os caminhos relativos das figuras valham.
    with tempfile.NamedTemporaryFile("w", suffix=".html", dir=HERE, delete=False, encoding="utf-8") as tmp:
        tmp.write(source)
        tmp_path = Path(tmp.name)
    try:
        renderer = os.environ.get("RENDERER", "")
        if renderer != "webkit" and not print_chrome(tmp_path):
            if sys.platform != "darwin":
                sys.exit("Chrome/Chromium falhou ou não foi encontrado; defina CHROME=/caminho/do/executável")
            renderer = "webkit"
        if renderer == "webkit":
            print_webkit(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)
    print(f"{OUT} ({figures} figuras, {tables} tabelas)")


if __name__ == "__main__":
    main()
