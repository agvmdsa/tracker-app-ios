# Notebooks de Aprendizado de Máquina do BluePoint

## Dados brutos

Os notebooks que recalculam os resultados leem as gravações brutas, que não estão no Git e ficam num
pacote à parte: [`dados-brutos-bluepoint.zip`](https://drive.google.com/file/d/1gDJyOPOeWS4v32OHmjMcHKwondEYyUeX/view?usp=sharing) (cerca de 2 MB, no Google Drive). Baixe e extraia o
pacote na **raiz do repositório**:

```
tracker-app-ios/
  bluepoint-insumos-avaliacao/acquisition/   D1 (iPhone, grade 5 × 5 m), pacote autenticado por SHA-256
  Fingerprints/Fingerprints/                 D2 (Pixel 6a, área de 10 × 5 m), um par CSV/JSON por posição
```

As duas pastas estão no `.gitignore`. Com elas no lugar, nenhum notebook precisa de variável de ambiente;
`TRACKERAPP_ACQUISITION_DIR` e `TRACKERAPP_D2_DIR` continuam valendo para apontar outras pastas. As figuras
só são gravadas com `ARTIGO_FIG_DIR`, e as tabelas da Seção 4 com `SECAO4_OUT_DIR`.

**Base D2** (Pixel 6a, sala 10 × 5 m, 50 posições; brutos em `Fingerprints/Fingerprints` ou `TRACKERAPP_D2_DIR`):

- [EDA D2](eda-d2.ipynb) inventaria e limpa a base, descreve o RSSI e traz oito visualizações (planta, distribuições, RSSI × distância, mapas por beacon, ausências, ruído e agregação, correlação e deriva, orientação) e o preparo das janelas.
- [Treino D2](treino-d2.ipynb) define métricas e validação agrupada (holdout espacial, GroupKFold, Leave-One-Position-Out, holdout temporal), compara os mesmos modelos da D1 — centro, beacon mais forte e Ridge (baseline) com k-NN, árvore e Random Forest, otimizados por Grid/Random Search, e analisa sobreajuste, estabilidade e generalização.
- [Fatores de projeto na D2](experimentos-extras-d2.ipynb) compara algoritmos com os mesmos beacons (proximidade, trilateração, fingerprinting, k-NN ponderado), varia a quantidade de beacons, aplica Kalman ao RSSI bruto, testa o tamanho da janela e compara iPhone (D1) × Pixel (D2).
- [Filtragem temporal na D2](filtros-temporais-d2.ipynb) compara o motor do aplicativo (port em Python do `PathLossPositioningEngine`, com e sem o limite de velocidade), os modelos por janela, a Random Forest com limite e filtros de partículas (PF-LD, PF-LDfit e PF-KR, no estilo de Murata et al. 2019) no holdout espacial e no LOPO; decompõe o ganho entre filtragem temporal e modelo de observação, mede a convergência ao longo da gravação e o atraso num teste de salto semissintético. Confere com `assert` (tolerância de 1 mm) os números do artigo. Com `RUN_SELECTION = False` (padrão), usa os hiperparâmetros já selecionados e leva poucos minutos; `True` refaz a seleção (~1 h). As figuras só são gravadas se `ARTIGO_FIG_DIR` apontar para uma pasta existente; `APP_REPLAY_CSV` (opcional) compara o port com a saída do replay em Kotlin (`applications/android/tools/replay`).

Os três primeiros usam `applications/ml/ml_demo/d2.py` e `d2_extras.py` (o mesmo código da API e da DAG `trackerapp_d2_pipeline`) e gravam as figuras do artigo em `docs/relatorio-ml/figuras/`. Para executar: instale `requirements.txt` e rode os notebooks na ordem acima (o treino leva cerca de 5 minutos).

**D1 e D2 juntas:**

- [Curvas de validação](curvas-validacao.ipynb) gera os números e as figuras da Seção 4 do artigo: curvas de validação de k-NN, CART, Random Forest, Ridge, AdaBoost e MLP nas duas bases (com a regra de 1 erro-padrão), diagnóstico de ajuste, LORO/LOPO, curva de aprendizado, LOO por janela e comparação pareada com as referências. Confere 217 valores publicados em `treino-d1.ipynb` e `treino-d2.ipynb` (216 reproduzidos; a exceção é um limite de intervalo de bootstrap, sensível à semente). Usa as funções de [`secao4.py`](secao4.py) e lê as duas bases do pacote de dados. Leva cerca de 8 minutos.

**Base D1:**

- [EDA D1](eda-d1.ipynb) lê a aquisição aprovada, descreve RSSI, cobertura e duplicatas e examina a base antes e depois do preparo das janelas.
- [Treino D1](treino-d1.ipynb) refaz a busca agrupada em cinco folds e compara quatro modelos com o centro de treino. A mesma função analítica é usada pela DAG que registra os experimentos no MLflow.
- [Explicabilidade D1](explicabilidade-d1.ipynb) explica com SHAP como os quatro modelos usam o RSSI de cada beacon: importância global, efeito do RSSI, coerência com a posição dos beacons, o que diferencia os maiores erros e a janela de maior erro explicada passo a passo.
- [Filtragem temporal na D1](filtros-temporais-d1.ipynb) repete na D1 os experimentos de `filtros-temporais-d2.ipynb`: port do motor do aplicativo com três calibrações (gravada, pelo centro da sala e ajustada por beacon), limite de velocidade sobre a Random Forest, filtros de partículas com hiperparâmetros escolhidos só nos cinco folds de 25/11, convergência e teste de salto. Leva cerca de 15 minutos.
- [Avaliação das coletas](avaliacao-trackerapp-coletas-validadas.ipynb) reproduz as tabelas e figuras dos resultados estáticos e de caminhada já calculados.

Use Python 3.12. Com o pacote de dados extraído (acima), rode na raiz do repositório:

```powershell
python -m venv .venv-notebook
.\.venv-notebook\Scripts\python.exe -m pip install -r notebooks/ml/requirements.txt
.\.venv-notebook\Scripts\python.exe notebooks/ml/reproduce.py --notebook eda
.\.venv-notebook\Scripts\python.exe notebooks/ml/reproduce.py --notebook treino
.\.venv-notebook\Scripts\python.exe notebooks/ml/reproduce.py --notebook xai
.\.venv-notebook\Scripts\python.exe notebooks/ml/reproduce.py --notebook filtros-d2
.\.venv-notebook\Scripts\python.exe notebooks/ml/reproduce.py --notebook filtros-d1
.\.venv-notebook\Scripts\python.exe notebooks/ml/reproduce.py --notebook curvas
.\.venv-notebook\Scripts\python.exe notebooks/ml/reproduce.py
.\.venv-notebook\Scripts\python.exe notebooks/ml/reproduce.py --check-only
```

No macOS ou no Linux, troque `.\.venv-notebook\Scripts\python.exe` por `.venv-notebook/bin/python`.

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
