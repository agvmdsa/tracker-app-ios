# Entrega de Machine Learning · BluePoint

## Problema, personas e proposta de valor

Em ambientes internos, a localização por satélite pode ter cobertura ou resolução
insuficiente. O BluePoint estima posições discretas em uma sala usando quatro
beacons BLE e a intensidade de sinal recebida por um telefone.

| Persona | Dor | Valor e uso proposto |
|---|---|---|
| Operador de laboratório | Precisa conferir onde foram feitas as coletas | Comparar posições previstas e cobertura dos beacons em um painel durante um ensaio. |
| Pesquisadora de localização | Precisa repetir experimentos e comparar modelos com o mesmo recorte | Revisar as partições, os resultados por gravação e a proveniência no Airflow e no MLflow. |
| Equipe de operação predial | Precisa localizar equipamentos em áreas sem GPS confiável | Investigar localização assistida por BLE em uma sala piloto, com calibração e validação próprias. |

O trabalho usa duas bases. A **D1** tem posições fixas e caminhadas numa grade
de 4 × 4 m, coletadas com o mesmo iPhone em dois dias. A **D2** tem 50 posições
fixas numa grade de 1 m que cobre uma área de 10 × 5 m da mesma sala (a D1 cobre 5 × 5 m), coletadas com um Pixel 6a
em um dia, e é avaliada em posições nunca vistas no treino. Pilotos com
equipamentos, outros ambientes ou navegação exigem coleta e avaliação próprias.

## Arquitetura

```mermaid
flowchart LR
    ESP["ESP32 · beacons fixos"] -->|BLE advertising · RSSI| Phones["iOS / Android · coleta de fingerprints"]
    Phones -->|CSV e JSON · exportação| Raw["Coletas aprovadas"]
    Raw -->|Bootstrap · manifesto e SHA-256| Acq["Aquisição D1 · montagem somente leitura"]

    Sim["Produtor simulado"] -->|MQTT 3.1.1 · QoS 1| Broker["Mosquitto"]
    Broker -->|tracker/+/ml-readings| Consumer["Consumidor MQTT"]
    Consumer -->|Validação e deduplicação| Pipeline["Pipeline · janelas de 3 s e inferência"]
    Pipeline -->|SQL · eventos, janelas e previsões| PG[("PostgreSQL")]
    Consumer -.->|ACK após commit| Broker

    Frozen["Pacote privado de serving autenticado"] --> Init["model-init"]
    Init -->|HTTP · publicação da referência| Tracking["MLflow · runs e modelos"]
    Init -->|URI e metadados| State[("Volume model_state")]
    State --> Predictor["Preditor · Random Forest congelada"]
    Tracking -->|HTTP · download do modelo| Predictor
    Pipeline -->|Features RSSI| Predictor
    Predictor -->|x/y em metros| Pipeline

    Batch["Airflow · DAG operacional"] -->|HTTP · health, process e metrics| API["FastAPI · extensão ML"]
    API --> Pipeline
    API -->|SQL · consultas| PG
    Dashboard["Dashboard · mapa e indicadores"] -->|HTTP · health, metrics e predictions| API

    Airflow["Airflow · DAG D1"] -->|HTTP · preparar, verificar e comparar| API
    API --> Experiments["Preparação D1, CV por gravação e holdout"]
    Acq --> Experiments
    Experiments -->|Partições e recibos privados| Derived[("Saída local de treinamento")]
    Experiments -->|HTTP · parâmetros, scores, modelos e gráficos| Tracking
    Tracking -->|SQL · metadados| PG
    Tracking -->|Arquivos| Artifacts[("Volume mlflow_data")]
    Batch -->|SQL · estado das DAGs| PG
    Airflow -->|SQL · estado das DAGs| PG

    RawD2["Coletas D2 · Pixel 6a"] -->|Montagem somente leitura| D2Prep["Preparo D2 · manifesto e janelas"]
    AirflowD2["Airflow · DAG D2"] -->|HTTP · preparar, treinar, implantar, replay e avaliar| API
    API --> D2Prep
    D2Prep --> D2Exp["Busca com GroupKFold por posição e holdout espacial"]
    D2Exp -->|HTTP · experimentos e registro do campeão| Tracking
    Tracking -->|HTTP · bluepoint-d2-posicao@champion| Router["Roteador D1/D2"]
    Replay["Replay MQTT das posições de teste"] -->|tracker/D2-REPLAY/ml-readings| Broker
    Pipeline -->|gravações d2-*| Router
    Router -->|x/y na área D2| Pipeline
    DashboardD2["Dashboard D2 · erro ao vivo"] -->|HTTP · /ml/d2/*| API
```

O roteador envia as gravações `d2-*` ao campeão D2 e mantém as demais no
preditor D1 congelado, porque cada base tem seu modelo. A D2 sobe
com a sobreposição `applications/ml/compose.d2.yaml`.

## Avaliação e interpretação

A busca em cinco folds usa o erro euclidiano médio por gravação, com o mesmo
peso para cada gravação. Use essa mesma agregação para comparar o ajuste no
treino, as previsões fora do fold e o holdout. O desvio entre folds ajuda a
contextualizar a estabilidade. O erro de treino vem do modelo ajustado com
todo o treino, enquanto cada estimativa de CV vem de um ajuste em quatro folds.

- Um erro baixo no treino e consistentemente maior em CV sugere sobreajuste.
  Verifique se a diferença persiste no holdout e considere a variação entre folds.
- Erros altos no treino e na validação, acompanhados de desempenho próximo ao
  baseline pelo centro, sugerem subajuste ou features pouco informativas.
- O erro médio resume a distância típica junto com a mediana. RMSE e p90 dão
  mais visibilidade aos erros grandes. Os resíduos assinados, previstos menos
  reais, permitem investigar viés em cada eixo.
- O holdout de outro dia mede estabilidade temporal no cenário D1. Generalizar
  para outros telefones, salas ou condições exige holdouts específicos.

Na saída histórica do [notebook de treino](../notebooks/ml/treino-d1.ipynb),
a Random Forest teve o menor erro médio no holdout (1,566 m), ante 1,906 m
do centro do treino. Ridge teve o menor p90 (2,460 m, ante 2,584 m da floresta),
embora seu erro médio fosse maior (1,660 m). A escolha depende de quanto
custam os erros na cauda da distribuição.

O erro histórico de ajuste da floresta foi 1,374 m por janela e o de CV,
1,840 m por gravação. Essa diferença sugere perda de desempenho fora da
amostra de ajuste, mas as ponderações diferentes impedem medir o tamanho
do sobreajuste pela subtração direta. Ridge ficou mais perto da baseline
em CV (1,989 m ante 2,105 m), um indício de capacidade limitada a investigar
com o novo erro de treino por gravação e os resíduos por eixo. O desempenho
de Ridge na cauda impede resumir seu comportamento a esse único indício.

### Base D2

A D2 usa os mesmos seis métodos da D1 (centro, *beacon* mais forte, Ridge,
k-NN, CART e Random Forest). Como há uma gravação por posição, todas as divisões
são agrupadas por posição: a busca usa GroupKFold com cinco folds nas 40
posições de treino, e o teste principal são dez posições nunca vistas. No
[notebook de treino D2](../notebooks/ml/treino-d2.ipynb), a Random Forest teve
o menor erro médio no holdout espacial (2,567 m), ante 3,238 m do centro e
2,849 m da Ridge, com a mesma ordem dos modelos da D1. CV (2,30 m),
Leave-One-Position-Out (2,33 m) e 30 holdouts sorteados (2,31 m) concordam.

- Os modelos regridem ao centro: o erro é de 2,9 m no perímetro e 1,8 m no
  miolo, e só 3% das janelas ficam a até 1 m.
- Um filtro de Kalman no RSSI bruto, escolhido por validação cruzada no
  treino, reduz o erro do holdout para 1,80 m. A memória do filtro ainda
  precisa ser avaliada em movimento.
- A precisão menor que a da D1 não pode ser atribuída só ao aparelho:
  aparelho, área coberta, posição dos beacons e protocolo de teste mudaram juntos.

Na execução da DAG D2 no Docker Compose, o replay MQTT das dez posições de
teste teve todos os 1.718 eventos persistidos, e o erro ao vivo nas 190
janelas foi igual ao da avaliação offline (2,568 m). Os detalhes estão no
[artigo](Projeto_ML_Grupo4.pdf), Seções 6 a 11.

Os valores acima foram lidos das saídas versionadas. A reprodução dos novos
artefatos exige o pacote de avaliação privado. O fluxo de experimentos mantém
a referência congelada de serving.

## Roteiro de apresentação

1. Apresente o problema, o mapa de componentes e as bases D1 e D2.
2. Com Docker Desktop em modo Linux, PowerShell e Python 3.12, rode na raiz
   `./applications/ml/demo.ps1 -TrainingData -InputsDirectory '<pasta-extraída>' -KeepRunning`.
   A pasta autorizada deve conter `serving/` e `acquisition/`. Use a opção
   `-Project` se precisar nomear a instância. O padrão é `trackerapp-candidate-ml`.
3. Abra [o dashboard](http://127.0.0.1:28000/ml/dashboard). Mostre a origem
   sintética, os contadores de eventos e previsões e a posição por janela.
   Use `docker compose -p trackerapp-candidate-ml -f applications/ml/compose.yaml ps -a` e os logs de
   `producer` e `consumer` para mostrar aquisição e consumo.
4. No [Airflow](http://127.0.0.1:28080), mostre as tarefas das DAGs
   `trackerapp_ml_batch` e `trackerapp_training_data`. Use as evidências
   locais geradas pelo script para confirmar janela processada, estado das
   tarefas e validação de montagem da aquisição.
5. No [MLflow](http://127.0.0.1:25000), mostre a baseline, os doze candidatos
   com cinco scores de fold e os quatro modelos comparados. Na run
   `random_forest` da comparação, abra `comparison.json` e `evaluation.png`.
   Contraste o identificador da referência em `/ml/health` com os modelos
   experimentais registrados.
6. Explique a ponderação por gravação, os resíduos e o limite de generalização.
   Trate o MQTT simulado como evidência de integração e o holdout como
   evidência da avaliação estática.
7. Para a D2, suba em `applications/ml` a sobreposição com
   `docker compose -f compose.yaml -f compose.d2.yaml up --build -d`. Os brutos
   D2 ficam em `Fingerprints/Fingerprints` ou em `TRACKERAPP_D2_DIR`. Dispare a DAG
   `trackerapp_d2_pipeline` no Airflow; ela leva cerca de 5 min. No MLflow, mostre os
   experimentos *BluePoint D2* e o modelo `bluepoint-d2-posicao@champion`. Abra
   [o dashboard D2](http://127.0.0.1:28000/ml/d2/dashboard) para o erro ao vivo e o
   mapa das previsões contra as marcas no chão.
8. Encerre com `docker compose -f applications/ml/compose.yaml down` usando
   `-p` com o mesmo projeto do passo 2 (inclua `-f applications/ml/compose.d2.yaml`
   se a D2 estiver no ar). Preserve os volumes para inspeção posterior.

Sem o pacote privado, apresente o diagrama e os notebooks versionados, rode
os testes independentes e registre a ausência da prova integrada de serving
e treinamento. O [guia da API](../applications/ml/API.md) descreve as portas
e os pré-requisitos do ambiente.
