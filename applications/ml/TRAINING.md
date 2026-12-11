# Preparação e experimentos D1

A DAG `trackerapp_training_data` tem três tarefas. Prepara partições imutáveis pela
API, verifica a paridade da floresta e executa a busca e comparação dos modelos
com o MLflow local. O bootstrap privado usa o leitor `ml_demo/d1_reader.py` e
confere o conteúdo do pacote contra o contrato versionado.

## Pacote de avaliação

O ZIP privado `bluepoint-insumos-avaliacao.zip` contém o pacote autenticado `serving/` e o subconjunto estático já preparado em `acquisition/`. Extraia o ZIP fora do repositório e use o comando de avaliação em [API.md](API.md). A aquisição é montada somente para leitura. A aplicação verifica o manifesto e os hashes dos arquivos ao preparar a base.

Para regenerar o ZIP antes da entrega, execute o comando abaixo a partir de `applications/ml` em um ambiente Python 3.12 com o lock instalado. Use o ZIP aprovado original e o pacote congelado de serving como fontes e escolha uma saída fora do repositório.

```powershell
python tools/package_review.py --archive 'C:\privado\coletas-aprovadas.zip' --source-assets 'C:\privado\serving' --out 'C:\privado\bluepoint-insumos-avaliacao.zip'
```

## Preparação a partir da aquisição original

A preparação usa uma cópia **byte a byte** do ZIP aprovado, SHA-256
`114242c4af986bfbbf4af3e24737c32bee05c12892a0e23c3ea43628b557eda3`.
O caminho pode ser qualquer um; o digest é verificado antes de abrir o ZIP. Os nomes
de todos os membros são validados antes das leituras. Apenas os 67 pares CSV/JSON
das quatro sessões estáticas D1 são selecionados, em ordem de gravação. Scripts,
HTML, caminhadas (inclusive descartadas), S1 e Android não entram no pacote.
O diretório de aquisição contém 134 arquivos com nomes por hash e um manifesto
privado, cujo hash também fica fixado no contrato público.

Execute os comandos a partir de `applications/ml`, usando Python 3.12 e as
dependências fixadas em `requirements-windows.lock.txt` ou `requirements-linux.lock.txt`.
No PowerShell, selecione o ambiente do projeto e um diretório **fora de pastas
sincronizadas** para o bootstrap. Substitua o caminho do ZIP pelo arquivo autorizado:

```powershell
$python = (Resolve-Path '.venv/Scripts/python.exe').Path
$privateRoot = Join-Path $env:LOCALAPPDATA ('Temp/ta-' + [guid]::NewGuid().ToString('N').Substring(0,8))
$env:TRACKERAPP_ACQUISITION_DIR = Join-Path $privateRoot 'acquisition'
& $python tools/bootstrap_training.py --archive '<caminho-do-ZIP-aprovado>' --out $env:TRACKERAPP_ACQUISITION_DIR
if ($LASTEXITCODE -ne 0) { throw 'Falha no bootstrap D1' }
& $python tools/verify_training_local.py --input $env:TRACKERAPP_ACQUISITION_DIR --output (Join-Path $privateRoot 'derived')
if ($LASTEXITCODE -ne 0) { throw 'Falha na prova local D1' }
```

Essa prova prepara, relê, treina a RF com os parâmetros já selecionados no CV
histórico e verifica as 551 previsões. Repete preparação e consumo, exigindo o
mesmo manifesto e recibo. Ela não exige Docker, servidor MLflow ou modelo de
serving e não grava nem promove um modelo novo. O bootstrap repetido só reutiliza
um pacote que ainda passa por todas as verificações de manifesto, bytes e features.
No Windows, use uma raiz temporária curta como acima: diretórios de sandbox com
nomes longos podem atingir o limite de caminho do sistema nas partições por gravação.

Para a prova pela API/Airflow, prepare também o serving conforme o README. O
modo de treino reutiliza a imagem principal `trackerapp-candidate-ml:local` e o
mesmo `up --build` do modo normal. O overlay adiciona somente a habilitação do
preparo e os mounts locais; não exige outra imagem nem uma sequência de builds.

```powershell
./demo.ps1 -TrainingData -Project trackerapp-candidate-review
```

`compose.training.yaml` monta somente `TRACKERAPP_ACQUISITION_DIR` em
`/acquisition-readonly`, com leitura apenas e sem criação automática de fonte
ausente. Seu padrão é `./.local/bootstrap/acquisition`, uma pasta específica do
repositório; use a variável acima para manter aquisição fora da área sincronizada.
A saída derivada é `./.local/training-data`, ignorada pelo Git. A aplicação falha
com instrução de bootstrap se o manifesto estiver ausente ou divergente. Não
aponte a variável para Downloads inteiro. Os processos de demonstração são locais
e o script encerra apenas seu projeto Compose ao terminar, inclusive em falha.
As evidências da execução ficam em `.local/evidence`.

## Contrato científico e proveniência

- Treino: 25/11/2026, 41 gravações e 872 janelas; holdout retrospectivo:
  26/11/2026, 26 gravações e 551 janelas, mesmo iPhone e mesma sala.
- Janela não sobreposta de 3 s desde `started_t_ms`, incluindo a última janela
  parcial. Deduplicação exata antes de agregar; mediana de RSSI em dBm, quatro
  beacons como strings (inclusive `00000000`), ausência = -105, mínimo dois.
- Alvos x/y em metros. Correção documentada D1-miolo P19: (-1,-1) → (-1,+1).
  As demais posições são preservadas; nenhuma inversão de eixo é inferida.
- Cinco folds por gravação só no treino, embaralhamento determinístico com seed
  20261201. Reutilização de partição valida o mapa de folds e a cobertura; nenhum
  fold é atribuído ao holdout.
- RF fixada pelo CV histórico: 48 árvores, profundidade máxima 10, folha mínima 5,
  `max_features=2`, bootstrap e seed 20261201. O holdout não seleciona parâmetros.
- O contrato público `assets/training_reference.json` fixa os hashes da seleção
  privada, das features e das 551 coordenadas. A prova compara bytes numéricos
  float64 little-endian; hash idêntico significa diferença de coordenadas 0 m.
  Não se infere ganho comparando populações diferentes.

A busca reproduz a grade de k-NN, CART, Random Forest e Ridge. Escolhe cada
configuração pelo erro médio fora dos folds com peso igual por gravação. A
referência pelo centro usa a média das coordenadas de treino. Compare o erro de
treino, a dispersão entre folds e as métricas do teste no [notebook de treino](../../notebooks/ml/treino-d1.ipynb).

No MLflow, abra os experimentos **BluePoint D1 - Baseline**,
**BluePoint D1 - Busca de hiperparâmetros** e **BluePoint D1 - Comparação de modelos**.
Eles contêm a referência pelo centro, 12 candidatos com os cinco folds e quatro
modelos comparados. A baseline e os quatro modelos são salvos no MLflow. A run da
Random Forest inclui `comparison.json` e `evaluation.png`, com a distribuição
acumulada do erro euclidiano e histogramas dos resíduos assinados por eixo. As
execuções são identificadas também pela versão do relatório, para que reexecutar
um dataset gere os novos artefatos sem reaproveitar runs anteriores ao relatório. O modelo servido pela API vem do experimento de
implantação da referência congelada.

A avaliação histórica completa inclui outros cenários. Este bootstrap reproduz
**somente o recorte estático D1**, que permaneceu idêntico no lote confirmado.
As seis caminhadas autorizadas/54 marcas pertencem a uma avaliação separada;
não entram no treino nem constituem validação de navegação. O aplicativo continua
usando o modelo de serving congelado, sem troca automática.

O manifesto de saída registra os hashes individuais, datas, gravações, remoção de
duplicatas, correção, partições, versões e limites do cenário. Esses detalhes
ficam apenas no diretório privado. Publicação das partições e do recibo usa
staging/renomeação; uma interrupção não ocupa o ID final. Ao reutilizar um ID ou
perder uma corrida de publicação, o dataset vencedor é validado novamente.

Testes focais (sem Docker):

```powershell
& $python -m unittest test_training_data tests.test_portable_training -v
```

Ao concluir a revisão, remova somente o diretório temporário criado em
`$privateRoot` depois de conferir seu caminho. Preserve o ZIP original. Não envie
o pacote privado, dados derivados com identidades ou modelos ao GitHub.

## Base D2

A D2 tem 50 gravações estáticas de 60 s (Pixel 6a, Android 16, 09/12/2026), uma por posição de uma
grade de 1 m numa sala de 10 × 5 m, com os mesmos quatro beacons do contrato. Os brutos não são
versionados: por padrão vêm de `Fingerprints/Fingerprints` na raiz do repositório (ou de
`D2_INPUT_ROOT`; no Compose, `TRACKERAPP_D2_DIR`, montado somente para leitura).

- `ml_demo/d2.py`: leitura, limpeza, janelas (mesmo contrato do serving), divisões, modelos e
  `run_analysis`, o protocolo completo usado pelos notebooks e pela DAG.
- `ml_demo/d2_extras.py`: algoritmos com os mesmos beacons, quantidade de beacons, Kalman,
  tamanho da janela, holdouts repetidos e comparação entre aparelhos.
- `ml_demo/d2_service.py`: preparo com manifesto, experimentos no MLflow, registro do campeão
  (`bluepoint-d2-posicao@champion`), roteador D1/D2, replay MQTT e avaliação ao vivo; também
  é uma CLI (`python -m ml_demo.d2_service all`, com MLflow SQLite em `.local/mlflow-d2`).
- `dags/trackerapp_d2_pipeline.py`: prepare → experimentos → implantação → replay MQTT do
  holdout → processamento em lote → avaliação ao vivo.

Validação: holdout espacial de 10 posições (2 por faixa de 2 m em x, semente 20261209), busca
com GroupKFold(5) por posição só no treino, Leave-One-Position-Out e holdout temporal (últimos
20 s). O campeão é o de menor erro de CV; o servido é o ajustado nas 40 posições de treino, para
que o replay do holdout continue fora da amostra. O reajuste em 50 posições fica no registro com
o alias `refit-50-posicoes`.

```sh
docker compose -f compose.yaml -f compose.d2.yaml up --build -d
docker compose exec airflow airflow dags trigger trackerapp_d2_pipeline   # ou pela UI em :28080
python verify_d2_local.py                                          # mesma sequência em processo, sem Docker
python -m unittest test_d2 -v
```

A sobreposição `compose.d2.yaml` também ajusta a infraestrutura para a D2, sem mudar a stack D1:

- `mosquitto.d2.conf` aumenta `max_queued_messages` para 10000. O replay publica ~1.700 eventos em
  segundos, e com o limite padrão (1000) o broker descartava mensagens destinadas ao consumidor.
- `D2_N_JOBS=2` limita os processos da busca de hiperparâmetros (o resultado não muda, as sementes
  são fixas) e `MLFLOW_SERVER_ENABLE_JOB_EXECUTION=false` desliga os executores de jobs do MLflow 3,
  não usados. Sem isso, a stack não cabia numa VM de ~4 GB do Docker Desktop.

Na execução de 10/12/2026 no Compose, a DAG concluiu as seis tarefas em ~5 min, o replay teve os
1.718 eventos persistidos e o erro ao vivo foi 2,568 m, igual ao offline. A evidência fica em
`.local/evidence/d2-docker-verification.json` (ignorado pelo Git).
