<p align="center">
  <img src="schematics/identidade/banner.svg" alt="BluePoint — localização indoor com Bluetooth. CESAR School, GP16" width="100%">
</p>

<h1 align="center">BluePoint</h1>

<p align="center">
  <a href="https://passionate-patience-production-152d24b5.up.railway.app"><b>Mapa ao vivo</b></a> ·
  <a href="https://passionate-patience-production-152d24b5.up.railway.app/ml"><b>Painel de ML</b></a> ·
  <a href="https://sites.google.com/cesar.school/gp16-localizao-indoor/home"><b>Google Sites</b></a> ·
  <a href="docs/Projeto_Embarcados_Grupo4.pdf"><b>Relatório</b></a> ·
  <a href="schematics/arquitetura/arquitetura.jpg"><b>Arquitetura</b></a>
</p>

Posicionamento interno com Bluetooth Low Energy: *beacons* ESP32 ficam fixos pela sala e um
celular (iOS ou Android) estima a própria posição pela intensidade do sinal deles e a envia a uma
API. Dois celulares próximos também se encontram por Ultra-Wideband (UWB). A mesma infraestrutura
BLE é a fonte de dados de um projeto de aprendizado de máquina (*fingerprinting*). Projeto do
Grupo 4 da disciplina de Sistemas Embarcados (CESAR School).

- **API:** https://tracker-app-ios-production.up.railway.app (`/health`, `/fixes/recent`,
  `/fixes/stream`)
- **Site:** https://passionate-patience-production-152d24b5.up.railway.app (mapa ao vivo) e
  [`/ml`](https://passionate-patience-production-152d24b5.up.railway.app/ml) (painel de ML: previsões
  do modelo D1 e resultados das bases D1 e D2)
- **API de ML:** https://bluepoint-ml-production.up.railway.app (`/ml/health`, `/ml/metrics`,
  `/ml/predictions`), lida pelo painel de ML
- **Dados brutos D1 e D2:** [`dados-brutos-bluepoint.zip`](https://drive.google.com/file/d/162hXXJ9EjrdOFogWG4sqkHxYsMkD2SVn/view?usp=sharing) (cerca de 2 MB), para reproduzir
  os notebooks; ver [notebooks/ml](notebooks/ml/README.md#dados-brutos)

O código do app iOS ainda usa o nome antigo, TrackerApp (`com.airtagclone.TrackerApp`), e o pacote
do app Android o seu, BlueGuide (`br.org.cesar.blueguide`).

## Pastas

| Pasta | O que tem |
|---|---|
| [`applications/ios/`](applications/ios/README.md) | App iOS (Swift/SwiftUI): UWB entre iPhones, posicionamento BLE e coletor de *fingerprints* |
| [`applications/android/`](applications/android/README.md) | App Android (Kotlin/Compose), o mesmo sistema; *replay* de gravações no computador |
| [`applications/api/`](applications/api/README.md) | API FastAPI + PostgreSQL + Mosquitto + Grafana |
| [`applications/web/`](applications/web/README.md) | Site em Next.js: mapa ao vivo (`/`) e painel de ML (`/ml`) |
| [`applications/ml/`](applications/ml/API.md) | Demo de ML: Airflow, MLflow, serviço do modelo ([treinamento](applications/ml/TRAINING.md)) |
| [`esp32-esp8266/`](esp32-esp8266/USAGE.md) | *Firmware* das ESP32 (*beacon* e coletor), PlatformIO |
| [`notebooks/ml/`](notebooks/ml/README.md) | Notebooks de EDA, treino e avaliação |
| [`docs/`](docs/README.md) | Relatórios (PDF) e a fonte do relatório |
| [`schematics/`](schematics/README.md) | Diagrama do sistema |
| [`scripts/`](scripts/mac-anchor.swift) | Utilitários, como anunciar um Mac como âncora BLE para testes |

`applications/api` e `applications/web` vieram de outro repositório (`api_tracker_app`), e
`applications/android` também (antes [`btloc`](https://github.com/filipe-ms/btloc)), sem o
histórico do Git; os READMEs deles ainda falam como se fossem a raiz em alguns trechos.

O formato das gravações de *fingerprint* (CSV, JSON e rota) está no
[README do iOS](applications/ios/README.md#3-fingerprinting-data-collection), e como o Android
coleta o mesmo, no [README do Android](applications/android/README.md#collecting-the-same-data-as-the-ios-app).

## Como rodar

Cada `Makefile` lista os alvos quando roda sem alvo (`make`, `make -C applications/android`,
`make -C applications/ios`, `make -C esp32-esp8266`). Da raiz:

| Comando | O que faz |
|---|---|
| `make android` | Compila, instala e abre o app Android no celular ligado por USB |
| `make android-setup` / `android-build` / `android-test` | Confere SDK e Java / só compila o APK / testes na JVM |
| `make android-devices` / `android-logs` | Lista os celulares ligados / mostra o log do app (Ctrl+C sai) |
| `make android-replay ARGS="<pasta ou .csv>"` | Recalcula gravações de *fingerprint* no computador (`ARGS=--help`) |
| `make ios TEAM=<seu time>` | Compila, instala e abre o app iOS no iPhone ligado ao Mac |
| `make ios-build` / `ios-test` / `ios-sim` | Só compila (assinado) / testes no simulador / roda no simulador |
| `make ios-devices` / `ios-open` | Lista os iPhones pareados / abre o projeto no Xcode |

Com mais de um celular ligado, escolha com `DEVICE=` (`make android DEVICE=<serial>` ou
`make ios DEVICE="iPhone de Ana"`); no iOS, `TEAM=` e `BUNDLE_ID=` também são repassados.
Requisitos, variáveis e os demais alvos: [iOS](applications/ios/README.md#commands-cd-applicationsios),
[Android](applications/android/README.md#commands-cd-applicationsandroid).

A chave da API fica fora do Git: os apps a leem de `Secrets.swift` (iOS) e `Secrets.kt` (Android),
que os Makefiles criam a partir do `.example` na primeira vez. Os apps compilam e rodam com o valor
de exemplo; para enviar dados à API, coloque nesses arquivos a chave real (o `API_KEY` do serviço
no Railway).

**ESP32** (`cd esp32-esp8266`): `make setup` (uma vez: venv com PlatformIO e `include/config.h`),
`make test`, `make flash ID=9F3C1A01` (grava e define o ID da placa) e `make monitor`. Guia
completo, incluindo onde colocar as placas: [`esp32-esp8266/USAGE.md`](esp32-esp8266/USAGE.md).

### Teste de bancada em resumo

1. Grave cada ESP32 com um ID próprio: `cd esp32-esp8266 && make setup && make flash ID=9F3C1A01`,
   depois a próxima placa com `ID=9F3C1A02`, e assim por diante.
2. Coloque as placas nos cantos de um quadrado (o teste de bancada usou 2,5 m de lado) e ligue-as.
3. Instale o app: `make ios TEAM=<seu time>` no iPhone, ou `make android` no Android.
4. Na tela do observador, toque em cada *beacon* em "Sinais próximos" e digite o x/y em metros.
5. Em "Calibração", fique no meio e toque em "Usar a leitura de agora" ao lado de "RSSI no
   centro"; depois encoste o celular num *beacon* e toque no botão ao lado de "RSSI encostado". A
   posição deve então ficar dentro do quadrado.

## Entrega de Aprendizado de Máquina

O BluePoint estima coordenadas de posição interna com o RSSI de quatro beacons BLE. A demo
recebe eventos de um coletor simulado por MQTT, grava no PostgreSQL, processa janelas e
disponibiliza previsões pela API e pelo dashboard.

As duas bases foram coletadas na mesma sala: a **base D1** cobre uma área de 5 × 5 m e a **base D2**, uma de 10 × 5 m.

- [Artigo de ML no template SBC](docs/Projeto_ML_Grupo4.pdf): bases D1 e D2 (fonte em `docs/relatorio-ml/`)
- [Arquitetura e avaliação](docs/ENTREGA-ML.md)
- [EDA (Base D1)](notebooks/ml/eda-d1.ipynb)
- [Treino, busca de hiperparâmetros e comparação dos modelos (Base D1)](notebooks/ml/treino-d1.ipynb)
- [Explicabilidade dos modelos com SHAP (Base D1)](notebooks/ml/explicabilidade-d1.ipynb)
- [Resultados estáticos e de caminhada (Base D1)](notebooks/ml/avaliacao-trackerapp-coletas-validadas.ipynb)
- [EDA (Base D2)](notebooks/ml/eda-d2.ipynb)
- [Treino, busca de hiperparâmetros e comparação dos modelos (Base D2)](notebooks/ml/treino-d2.ipynb)
- [Fatores de projeto: algoritmos, quantidade de beacons, Kalman, aparelhos (Base D2)](notebooks/ml/experimentos-extras-d2.ipynb)
- [Bases de dados de treino e modelos](https://drive.google.com/drive/u/2/folders/11aNzA-PWEuw9fn1qkXio96ka2nTGH01V): D1 (sala 5 × 5) e D2 (sala 10 × 5, com os `.pkl` dos seis modelos)

Para reproduzir no Windows, use Docker Desktop com contêineres Linux, Docker Compose,
PowerShell e Python 3.12. Extraia o pacote privado `bluepoint-insumos-avaliacao.zip` em uma
pasta local fora da sincronização. O pacote é distribuído em canal restrito e contém as
pastas `acquisition` e `serving`. Na raiz do clone, rode:

```powershell
./applications/ml/demo.ps1 -TrainingData -InputsDirectory 'C:\caminho\pacote-extraido' -KeepRunning
```

O comando autentica o pacote de inferência, sobe os serviços, executa as duas DAGs e confere
as janelas, as previsões e os experimentos no MLflow. A DAG D1 separa treino e teste, faz a
busca em cinco folds por gravação e compara quatro modelos e a referência pelo centro.
O modelo em uso na API continua sendo a Random Forest de referência.

### Base D2 (Pixel 6a, sala 10 × 5 m)

Os brutos D2 (pares CSV/JSON) não são versionados (estão no [pacote de dados brutos](https://drive.google.com/file/d/162hXXJ9EjrdOFogWG4sqkHxYsMkD2SVn/view?usp=sharing)); por padrão são lidos de `Fingerprints/Fingerprints`
na raiz do clone (ou de `TRACKERAPP_D2_DIR`). Com o pacote de serving já preparado (`.local/bootstrap/serving`,
ver [API.md](applications/ml/API.md)), um único comando sobe tudo, a partir de `applications/ml`:

```sh
docker compose -f compose.yaml -f compose.d2.yaml up --build -d
```

No Airflow, dispare a DAG `trackerapp_d2_pipeline`: ela prepara a D2, registra os experimentos no
MLflow (baseline, otimização, comparação e fatores de projeto), implanta o campeão, reproduz por MQTT as posições
de teste e avalia as previsões. O painel D2 fica em <http://127.0.0.1:28000/ml/d2/dashboard>.
Sem Docker, `python verify_d2_local.py` (em `applications/ml`) executa a mesma sequência em processo.

Com a demo rodando, abra o [dashboard](http://127.0.0.1:28000/ml/dashboard),
o [MLflow](http://127.0.0.1:25000) e o [Airflow](http://127.0.0.1:28080).
O guia da [API](applications/ml/API.md) tem as opções de Python, portas e desligamento.
O guia de [treinamento](applications/ml/TRAINING.md) explica o pacote e a validação.
O [guia dos notebooks](notebooks/ml/README.md) descreve a execução independente.

## Equipe do Grupo 4

- Anderson Gabriel ([@agvmdsa](https://github.com/agvmdsa))
- Debora Souza ([@DeboraCASouza](https://github.com/DeboraCASouza))
- Filipe Macedo ([@filipe-ms](https://github.com/filipe-ms))
- Pedro Gusmao ([@PedroGusma0](https://github.com/PedroGusma0))
- Camila Cirne ([@camilacirne](https://github.com/camilacirne))
- Yuri Cavalcanti ([@yuricavalcanti06](https://github.com/yuricavalcanti06))
- Rafael Peixoto ([@rafael-zzz](https://github.com/rafael-zzz))
- Raphael Vilela ([@rafatito03](https://github.com/rafatito03))
