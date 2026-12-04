# Extensão local da API versionada

O entrypoint `ml_demo.api:app` importa a aplicação real em `applications/api/app/main.py`, preservada no checkout. Não há snapshot `upstream/`. O Docker usa o contexto da raiz do repositório e copia essa mesma API. As rotas `/health`, `/sightings`, `/fixes`, `/fixes/recent`, `/fixes/stream` e `/fingerprints` permanecem disponíveis; a extensão acrescenta `/ml/*` e o dashboard em `/ml/dashboard`.

## Execução para avaliação

Use PowerShell no Windows, Python 3.12 e Docker Desktop em execução. Receba o arquivo privado `bluepoint-insumos-avaliacao.zip` junto da entrega e extraia em uma pasta local fora do repositório. A raiz extraída deve conter `serving/` e `acquisition/`. No diretório `applications/ml`, execute

```powershell
./demo.ps1 -TrainingData -InputsDirectory 'C:\caminho\bluepoint-insumos'
```

`-InputsDirectory` prepara o pacote de serving depois de verificar os hashes e configura a pasta de aquisição para o Compose. Use `-KeepRunning` na apresentação para manter as telas abertas. O launcher localiza Python 3.12 pelo `py` ou por um comando Python disponível no `PATH`. Para reaproveitar um ambiente com o lock instalado, acrescente `-Python 'C:\caminho\python.exe'`.

## Preparação individual para desenvolvimento

O pacote RF congelado e a fixture derivada de 551 entradas são materiais de auditoria locais, excluídos do Git. O pacote MLflow serializado não deve ser carregado de uma fonte desconhecida. `assets/serving_reference.json` fixa os hashes de cada arquivo selecionado, inclusive contrato, protocolo, modelo e fixture; não contém leituras brutas. Disponibilize explicitamente um diretório com esses materiais, sem depender do nome ou da localização do histórico:

```powershell
# A partir de applications/ml, Python 3.12 com o lock correspondente.
python tools/bootstrap_serving.py --source-assets <diretorio-local-do-pacote-verificado>
```

A ferramenta só lê os arquivos selecionados e autenticados e publica `.local/bootstrap/serving` atomicamente. Uma repetição aceita conteúdo idêntico e recusa divergência. O diretório pode ser transportado como material privado junto a uma cópia nova do checkout; nunca há busca implícita em Downloads ou nas avaliações antigas. Não há treino nem promoção de modelo nessa etapa. O RF é restrito a pontos fixos no mesmo ambiente/iPhone; caminhada não está validada como navegação.

## Execução com insumos já preparados

```powershell
./demo.ps1
# Alternativa: reaproveitar um Python 3.12 com as dependências do lock, sem instalar nele:
./demo.ps1 -Python <caminho-absoluto-do-python.exe>
# Com preparo D1: faça primeiro o bootstrap descrito em TRAINING.md.
./demo.ps1 -TrainingData -Python <caminho-absoluto-do-python.exe>
```

O ambiente gerenciado `.venv` sincroniza o lock em toda tentativa. `-Python` apenas valida o ambiente externo. API: `http://127.0.0.1:28000/ml/dashboard`; MLflow: `http://127.0.0.1:25000`; Airflow: `http://127.0.0.1:28080`. Postgres e MQTT ficam em 25432 e 21883. As variáveis `API_PORT`, `MLFLOW_PORT`, `AIRFLOW_PORT`, `POSTGRES_PORT` e `MQTT_PORT` permitem outro conjunto de portas locais. As únicas credenciais são valores sintéticos de laboratório. O projeto Compose padrão é `trackerapp-candidate-ml`, a imagem é `trackerapp-candidate-ml:local`. Não execute duas instâncias usando os mesmos volumes/projeto; use `-Project` e portas livres quando necessário.

O launcher encerra somente os containers do projeto informado, inclusive após falha. `-KeepRunning` deixa esses serviços para inspeção manual; nesse caso encerre com `docker compose -p <projeto> down --remove-orphans` (adicione `-f compose.yaml -f compose.training.yaml` se usou treino). Volumes persistem. Estado, evidências e datasets derivados ficam em `.local`, fora da seleção Git.

## Verificações locais

```powershell
python -m unittest discover -p 'test_*.py'
docker compose -f compose.yaml config --quiet
```

Os testes nativos usam SQLite descartável e a API real do checkout, sem afirmar equivalência operacional ao Postgres/MQTT/Airflow. A prova de serviços é o fluxo real de `demo.ps1`: 551 previsões pela API com diferença máxima zero, contrato inválido recusado, eventos sintéticos e fixture derivada via MQTT/persistência/inferência, DAG batch e releitura do MLflow. Os recibos só são gerados depois das respectivas verificações. Os dois tipos de entrada são explicitamente distintos de novas coletas físicas.
