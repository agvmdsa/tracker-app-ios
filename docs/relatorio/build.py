"""Gera docs/Projeto_Embarcados_Grupo4.pdf a partir de relatorio.html.

Substitui cada <!--CODE:caminho--> pelo conteúdo atual do arquivo do repositório (assim os
apêndices nunca ficam desatualizados) e imprime o resultado com o Chrome em modo headless.

    python3 docs/relatorio/build.py            # na raiz do repositório
    CHROME=/caminho/do/chrome python3 docs/relatorio/build.py
"""

import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
OUT = HERE.parent / "Projeto_Embarcados_Grupo4.pdf"

CHROME_CANDIDATES = [
    os.environ.get("CHROME", ""),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Google Chrome 2.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
]

listing = 0


def code_block(match: re.Match) -> str:
    global listing
    rel = match.group(1).strip()
    text = (REPO / rel).read_text(encoding="utf-8").rstrip("\n")
    listing += 1
    lines = "".join(f'<span class="l">{html.escape(line) or " "}</span>' for line in text.split("\n"))
    return (
        f'<div class="lst"><p class="lcap">Listagem {listing}. <code>{html.escape(rel)}</code></p>'
        f"<pre>{lines}</pre></div>"
    )


def main() -> None:
    source = (HERE / "relatorio.html").read_text(encoding="utf-8")
    rendered = re.sub(r"<!--CODE:(.+?)-->", code_block, source)

    chrome = next((c for c in CHROME_CANDIDATES if c and Path(c).exists()), None)
    if chrome is None:
        sys.exit("Chrome/Chromium não encontrado; defina CHROME=/caminho/do/executável")

    # O HTML gerado fica ao lado do original para que os caminhos relativos das figuras valham.
    with tempfile.NamedTemporaryFile("w", suffix=".html", dir=HERE, delete=False, encoding="utf-8") as tmp:
        tmp.write(rendered)
        tmp_path = Path(tmp.name)
    try:
        subprocess.run(
            [
                chrome,
                "--headless",
                "--disable-gpu",
                "--no-pdf-header-footer",
                "--allow-file-access-from-files",
                f"--print-to-pdf={OUT}",
                tmp_path.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=120,
        )
    finally:
        tmp_path.unlink(missing_ok=True)
    print(f"{OUT.relative_to(REPO)} ({listing} listagens)")


if __name__ == "__main__":
    main()
