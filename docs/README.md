Relatórios técnicos do BluePoint.

- **[Projeto_Embarcados_Grupo4.pdf](Projeto_Embarcados_Grupo4.pdf)** — o relatório entregue.
- **[Projeto_ML_Grupo4.pdf](Projeto_ML_Grupo4.pdf)** — artigo de Aprendizado de Máquina no template SBC da disciplina.
- `relatorio/relatorio.html` — fonte do texto; `relatorio/sbc.css` — formatação no padrão SBC
  (A4, Times 12 pt); `relatorio/figuras/` — figuras.
- `artigo-ml/artigo.html` — fonte do artigo de Aprendizado de Máquina; `artigo-ml/sbc.css` — formatação
  do template SBC (A4, margens 3,5/2,5/3,0 cm, Times 12 pt, sem número de página);
  `artigo-ml/figuras/` — figuras (as da EDA e da avaliação vêm dos notebooks em `notebooks/ml/`;
  `fig_residuos.py` e `fig_arquitetura.py` geram as duas restantes).
- `requisitos/` — especificação da disciplina, template SBC, comentário do professor e artigos de referência (Murata et al. 2019; Wichmann 2022; Wichmann e Leyer 2021).

Para levar o artigo de Aprendizado de Máquina ao template LaTeX da SBC (por exemplo, no Overleaf),
use `artigo-ml/artigo.tex`: substitua todo o conteúdo do `.tex` principal do template por ele e envie a
pasta `artigo-ml/figuras/` para o projeto. No LaTeX, os links dos notebooks viram notas de rodapé; no
PDF gerado pelo HTML, as mesmas notas aparecem antes das referências. Depois de editar o HTML, gere o
`.tex` de novo com `python3 docs/artigo-ml/para_latex.py`.

Para gerar os PDFs de novo (precisa do Google Chrome ou Chromium instalado), na raiz do repositório:

```sh
python3 docs/relatorio/build.py
python3 docs/artigo-ml/build.py
```

O script do relatório copia para os apêndices o conteúdo atual dos arquivos de código citados
(`<!--CODE:caminho-->` no HTML), então as listagens acompanham o repositório. O script do artigo
numera figuras e tabelas (`{{fig:chave}}`, `{{tab:chave}}`) e, no macOS, recorre ao WebKit do sistema
(`html2pdf.swift`) se o Chrome não estiver disponível. Para não sobrescrever o PDF entregue, use
`OUT_PDF=/tmp/rascunho.pdf python3 docs/artigo-ml/build.py`.
