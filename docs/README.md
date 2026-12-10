Relatórios técnicos do BluePoint.

- **[Projeto_Embarcados_Grupo4.pdf](Projeto_Embarcados_Grupo4.pdf)** — o relatório entregue.
- **[Projeto_ML_Grupo4.pdf](Projeto_ML_Grupo4.pdf)** — artigo de Aprendizado de Máquina no template SBC da disciplina,
  sobre as bases D1 e D2. Fonte em `relatorio-ml/relatorio.html` (mesma folha `relatorio/sbc.css`); figuras em
  `relatorio-ml/figuras/`, geradas pelos notebooks `notebooks/ml/*-d2.ipynb`. Gere com
  `python3 docs/relatorio-ml/build.py`.
- **[especificacao-extra.md](especificacao-extra.md)** — o que foi feito em cada item da especificação extra
  (algoritmos, quantidade de beacons, Kalman, aparelhos) e os protocolos dos itens ainda não medidos.
- `relatorio/relatorio.html` — fonte do texto; `relatorio/sbc.css` — formatação no padrão SBC
  (A4, Times 12 pt); `relatorio/figuras/` — figuras.

Para gerar o PDF de novo (precisa do Google Chrome ou Chromium instalado), na raiz do repositório:

```sh
python3 docs/relatorio/build.py
```

O script copia para os apêndices o conteúdo atual dos arquivos de código citados
(`<!--CODE:caminho-->` no HTML), então as listagens acompanham o repositório.
