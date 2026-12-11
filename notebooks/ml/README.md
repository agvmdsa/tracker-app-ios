# Notebooks de Aprendizado de Máquina do BluePoint

**Base D2** (Pixel 6a, sala 10 × 5 m, 50 posições; brutos em `Fingerprints/Fingerprints` ou `TRACKERAPP_D2_DIR`):

- [EDA D2](eda-d2.ipynb) inventaria e limpa a base, descreve o RSSI e traz oito visualizações (planta, distribuições, RSSI × distância, mapas por beacon, ausências, ruído e agregação, correlação e deriva, orientação) e o preparo das janelas.
- [Treino D2](treino-d2.ipynb) define métricas e validação agrupada (holdout espacial, GroupKFold, Leave-One-Position-Out, holdout temporal), compara os mesmos modelos da D1 — centro, beacon mais forte e Ridge (baseline) com k-NN, árvore e Random Forest, otimizados por Grid/Random Search, e analisa sobreajuste, estabilidade e generalização.
- [Fatores de projeto na D2](experimentos-extras-d2.ipynb) compara algoritmos com os mesmos beacons (proximidade, trilateração, fingerprinting, k-NN ponderado), varia a quantidade de beacons, aplica Kalman ao RSSI bruto, testa o tamanho da janela e compara iPhone (D1) × Pixel (D2).

Os três usam `applications/ml/ml_demo/d2.py` e `d2_extras.py` (o mesmo código da API e da DAG `trackerapp_d2_pipeline`) e gravam as figuras do artigo em `docs/relatorio-ml/figuras/`. Para executar: instale `requirements.txt` e rode os notebooks na ordem acima (o treino leva cerca de 5 minutos).

**Base D1:**

- [EDA D1](eda-d1.ipynb) lê a aquisição aprovada, descreve RSSI, cobertura e duplicatas e examina a base antes e depois do preparo das janelas.
- [Treino D1](treino-d1.ipynb) refaz a busca agrupada em cinco folds e compara quatro modelos com o centro de treino. A mesma função analítica é usada pela DAG que registra os experimentos no MLflow.
- [Explicabilidade D1](explicabilidade-d1.ipynb) explica com SHAP como os quatro modelos usam o RSSI de cada beacon: importância global, efeito do RSSI, coerência com a posição dos beacons, o que diferencia os maiores erros e a janela de maior erro explicada passo a passo.
- [Avaliação das coletas](avaliacao-trackerapp-coletas-validadas.ipynb) reproduz as tabelas e figuras dos resultados estáticos e de caminhada já calculados.

Use Python 3.12. Extraia o [pacote privado](../../applications/ml/TRAINING.md#pacote-de-avaliação) e rode na raiz do repositório:

```powershell
python -m venv .venv-notebook
.\.venv-notebook\Scripts\python.exe -m pip install -r notebooks/ml/requirements.txt
$env:TRACKERAPP_ACQUISITION_DIR = 'C:\caminho\pacote-extraido\acquisition'
.\.venv-notebook\Scripts\python.exe notebooks/ml/reproduce.py --notebook eda
.\.venv-notebook\Scripts\python.exe notebooks/ml/reproduce.py --notebook treino
.\.venv-notebook\Scripts\python.exe notebooks/ml/reproduce.py --notebook xai
.\.venv-notebook\Scripts\python.exe notebooks/ml/reproduce.py
.\.venv-notebook\Scripts\python.exe notebooks/ml/reproduce.py --check-only
```

No Jupyter, selecione o ambiente instalado e execute todas as células. A EDA, o treino e a
explicabilidade usam o mesmo leitor autenticado da DAG. As quatro cópias salvas incluem saídas agregadas.
O executor valida os resultados antes de gravar o notebook. Use `--check-only` para
conferir as saídas salvas. O notebook de avaliação histórica usa apenas CSVs e o manifesto
versionados em `data/`.

Dados selecionados (cerca de 106 kB no total):

| Arquivo | Conteúdo e finalidade |
| --- | --- |
| `metrics.csv` | 18 linhas: seis métodos em três cenários; contagens, erro médio/mediano/p90 em metros, fração até 1 m e média por gravação. Alimenta as tabelas e comparações. |
| `predictions.csv` | 875 linhas: 551 previsões RF estáticas e 54 marcas × seis métodos de caminhada. Somente cenário, modelo, rótulo estável de gravação, sentido, referência x/y, previsão x/y e erro. Permite conferir métricas, curvas e diferenças por rota. |
| `replay_metrics_common.csv` | 14 linhas agregadas no subconjunto comum ao replay real, com 527 endpoints estáticos e 48 marcas de caminhada. |
| `lineage_counts.csv` | Sete categorias de contagens anteriores/novas para o gráfico de curadoria; não contém identidade de arquivos. |
| `provenance.json` | Hash do lote autorizado, hashes das fontes e dos CSVs selecionados, protocolo e contagens. A identidade original das gravações não é exportada. |

Os rótulos `recording_01`…`recording_26` e `route_01`…`route_06` seguem a ordenação estável das gravações na fonte verificada. O sentido horário/anti-horário é preservado. Foram removidos RSSI observado, timestamps por evento, nomes originais de gravação/rota, IDs de aparelhos, inventários brutos, logs e modelos. As coordenadas e os resultados derivados permanecem intencionalmente para a auditoria científica; esses rótulos não constituem garantia geral de anonimização.

As 67 gravações D1 (872 janelas de treino em 25/11 e 551 de teste em 26/11) permanecem inalteradas. As caminhadas incluem seis rotas válidas/54 marcas, com sensibilidade em 42 marcas interiores; duas rotas descartadas ficaram fora e uma válida antes ausente entrou. RF estática mantém erro médio 1,566 m. Trata-se de teste retrospectivo no mesmo iPhone/sala e pontos físicos, sem validação Android, espacial ou de navegação contínua. A seleção por CV e os modelos existentes foram preservados; a mudança do conjunto de caminhada não é ganho de treinamento. O replay usa a calibração registrada, sem reajuste pelo teste. O limiar de 1 m é ilustrativo.

Esta pasta não contém os brutos ou os pesos necessários para repetir aquisição/treinamento/replay. Ela reproduz tabelas e gráficos dos resultados já calculados. O bootstrap privado e a execução do preparo/treino têm instruções próprias em `applications/ml`; os dados reais ficam fora da seleção Git. A seleção de resultados não altera o artigo SBC ou o modelo servido.
