# Candidato local de integração ML — para revisão

Esta árvore é um checkout real de `agvmdsa/tracker-app-ios`, fixado no commit `2c1a2b925546f3eae6e9afe569d775bfe2e1e236`, na branch local `ml-portable-local`. A referência remota obtida tinha esse mesmo commit. Não há commit novo, push, PR ou publicação. A API em `applications/api/app` continua inalterada.

## Equipe

1. Anderson Gabriel
2. Debora Souza
3. Filipe Macedo
4. Pedro Gusmao
5. Camila Cirne
6. Yuri Cavalcanti
7. Rafael Peixoto
8. Raphael Vilela

Afiliação comum: CESAR School. Os e-mails informados constam no artigo local. Os perfis GitHub continuam pendentes de confirmação; não foram inferidos dos e-mails. O nome da branch foi ajustado sem reescrever commits; os recibos de validação anteriores mantêm o nome histórico.

## Seleção proposta para o repositório

- `applications/ml/`: extensão FastAPI, MQTT, duas DAGs Airflow, dashboard, Compose, locks, bootstrap explícito e testes. O Docker usa o código versionado em `applications/api/app`; não existe pasta `upstream` na extensão.
- `notebooks/ml/`: notebook neutro executado, executor, versões e cinco arquivos pequenos de resultados/proveniência. São 18 métricas, 551 previsões RF estáticas e 54 marcas × seis métodos de caminhada. Identificadores originais e horários absolutos foram substituídos por rótulos estáveis; não há RSSI bruto nessa seleção.
- `.gitignore` e `.dockerignore`: excluem bootstrap privado, modelos, coletas, instalações, runtime, logs e evidências. O contexto Docker permite somente API e extensão; dados privados entram por montagem explícita em leitura. `.gitattributes` preserva os bytes dos CSVs derivados para que os hashes permaneçam válidos em checkouts Windows e Linux.
- Este arquivo e os READMEs dos componentes descrevem o que é necessário para repetir a execução.

Os resultados históricos e o artigo SBC não fazem parte desta mudança. O notebook apresenta resultados já verificados; não declara uma EDA nova ou uma navegação validada.

## Materiais locais necessários, fora da seleção Git

O RF é um ativo necessário e **não é obtido implicitamente de outra avaliação**. Seu pacote MLflow selecionado, contrato e fixture derivada estão em `applications/ml/.local/bootstrap/serving/`, com 14 arquivos autenticados por `applications/ml/assets/serving_reference.json`. São fornecidos como material local explícito, separado do diff público, incluindo `model/MLmodel`, `model/python_model.pkl`, código de inferência, ambientes e contrato. A identidade e os hashes são os do RF já servido; não houve promoção ou troca do modelo. Caches e o tracking histórico não são necessários.

Para outro checkout, fornecer esse diretório de materiais ao bootstrap. O script recusa ausência ou divergência de arquivo/hash, sem procurar modelos fora da entrada informada:

```powershell
py -3.12 -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r applications/ml/requirements-windows.lock.txt
& ./.venv/Scripts/python.exe applications/ml/tools/bootstrap_serving.py --source-assets '<diretorio-do-pacote-local-fornecido>'
```

O ZIP aprovado de aquisição também é material privado. O comando abaixo autentica seu SHA-256 e disponibiliza **somente 67 pares D1**, sem caminhadas, fases rejeitadas ou Android. Recomenda-se uma pasta TEMP curta fora de diretórios sincronizados. A aquisição é montada somente para leitura; as partições derivadas ficam em `.local/training-data`, fora da seleção Git.

```powershell
$acquisition = Join-Path $env:LOCALAPPDATA 'Temp/ta-d1-bootstrap'
& ./.venv/Scripts/python.exe applications/ml/tools/bootstrap_training.py --archive '<zip-aprovado>' --out $acquisition
$env:TRACKERAPP_ACQUISITION_DIR = $acquisition
& ./applications/ml/demo.ps1 -Python (Resolve-Path ./.venv/Scripts/python.exe).Path -TrainingData -Project trackerapp-review-local
```

O protocolo histórico de 100 CSVs permanece arquivado no projeto de análise; não é uma dependência deste candidato. A preparação selecionada preserva as mesmas 67 gravações, 872/551 janelas, folds, correção P19 e paridade nas 551 previsões. Nenhuma coleta é proposta como dado público.

## Notebook e execução

```powershell
& ./.venv/Scripts/python.exe -m pip install -r notebooks/ml/requirements.txt
& ./.venv/Scripts/python.exe notebooks/ml/reproduce.py
```

O executor resolve os CSVs pelo diretório do notebook, confere hashes e as métricas reconstruíveis e salva seis gráficos. Leia [notebooks/ml/README.md](notebooks/ml/README.md), [API.md](applications/ml/API.md) e [TRAINING.md](applications/ml/TRAINING.md) para contratos, pré-requisitos e comandos de teste.

As portas padrão são locais e separadas da demo anterior: API 28000, MQTT 21883, Postgres 25432, MLflow 25000 e Airflow 28080. Não execute enquanto estiverem ocupadas; os parâmetros documentados permitem trocar as portas. `demo.ps1` encerra somente o projeto informado e preserva volumes. A execução normal requer Docker Desktop local; não há serviço de produção ou credencial real configurado.

## Auditar antes de decidir qualquer publicação

Na raiz desta cópia:

```powershell
git branch --show-current
git rev-parse HEAD
git status --short --untracked-files=all
git diff --stat
git diff -- applications/api
git diff --check
```

As adições recebem somente intenção de inclusão no índice para permitir que `git diff` apresente o conteúdo completo. Nenhum conteúdo é commitado. `.local/` e os materiais provisionados continuam ignorados. A evidência técnica anterior fica em `.local/VERIFICACAO.md` e `.local/verification.json`, preservados como históricos. `.local/branch-rename-20261202.json` registra a renomeação sem mudança de HEAD, diff, índice ou remoto. O guia recebeu depois somente a atualização editorial da equipe e do nome operacional. Esses recibos não fazem parte da seleção pública.

O teste de posição continua retrospectivo, no mesmo iPhone e sala. Caminhadas são avaliadas somente nas marcas sincronizadas; isso não é validação de navegação contínua ou entre aparelhos. Autoria, publicação e conteúdo acadêmico final continuam sujeitos à revisão humana.
