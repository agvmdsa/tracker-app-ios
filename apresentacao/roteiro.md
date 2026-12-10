# Roteiro da apresentação — BluePoint (GP16)

**Duração sugerida:** 18 a 20 minutos, mais perguntas. **Slides:** `slides.html` (19 slides, bem visuais: a fala carrega o conteúdo).
Tempos por slide são estimativas para ensaiar. As falas são sugestões: adaptem ao jeito de falar de quem apresenta.

| # | Slide | Tempo |
|---|---|---|
| 1 | Capa | 0:30 |
| 2 | O problema | 1:00 |
| 3 | Evidências | 1:00 |
| 4 | Para quem é (perfis) | 1:30 |
| 5 | Como resolve | 1:00 |
| 6 | Como a gente calcula | 1:30 |
| 7 | O aplicativo | 1:00 |
| 8 | Arquitetura de ponta a ponta | 2:00 |
| 9 | Como coletamos os dados (vídeo) | 1:00 |
| 10 | Do dado rotulado à previsão (ML) | 2:00 |
| 11 | Local ou no servidor | 1:30 |
| 12 | Docker | 1:00 |
| 13 | MLflow e Airflow | 1:00 |
| 14 | Por que essas escolhas (decisões técnicas) | 1:30 |
| 15 | Inovação | 1:00 |
| 16 | A aplicação funcionando (vídeo) | 1:00 |
| 17 | O que ainda limita (limitações) | 1:30 |
| 18 | Próximos passos | 0:30 |
| 19 | Encerramento | 0:30 |

---

## 1. Capa (0:30)
Apresentar o grupo e o nome: **BluePoint**, localização indoor com Bluetooth. Projeto 6, CESAR School.
> "Somos o GP16. O BluePoint ajuda uma pessoa a saber onde está dentro de um lugar fechado, onde o GPS não funciona bem."

## 2. O problema (1:00)
Três perguntas: onde estou, como chego lá, onde deixei. O projeto nasceu de dois relatos do próprio grupo: esquecer onde parou o carro e se perder em shoppings.
> "A gente começou com duas queixas reais de colegas. A pesquisa mostrou que era um problema mais amplo: desorientação espacial em ambientes grandes e fechados."

## 3. Evidências (1:00)
Os três números da Desk Research. Reforçar que o custo recai sobre quem opera o espaço.
- 33,7% dos condutores esquecem onde estacionaram pelo menos uma vez por mês (Nissan UK); busca de ~13 min (Halfords).
- 31,8 min por semana por funcionário de hospital ajudando alguém a se localizar (301 profissionais, EUA).
- 44% relatam incivilidade de usuários frustrados por não se orientar.
> "O custo é real, mas ninguém mede. Isso é ao mesmo tempo a oportunidade e o desafio."

## 4. Para quem é (1:30)
Três perfis, não pessoas fictícias: cada um vem da pesquisa. Cada slide tem pouco texto, então vale explicar com as palavras de vocês.
- **Motorista:** esquece onde parou. O BluePoint deixa marcar o local e voltar até ele.
- **Visitante:** anda em círculos no shopping, sente ansiedade espacial. Vê a própria posição sem parear nada.
- **Gestor:** a equipe gasta tempo orientando e ele não tem dados. Tem mapa ao vivo e painéis de ocupação e permanência.
> "Quem se perde é o usuário, mas quem paga a conta é o gestor. Por isso olhamos para os três."

## 5. Como resolve (1:00)
Quatro passos: beacons, celular, posição, mapa. Destacar que não precisa de pareamento nem de infraestrutura cara.
> "Placas baratas anunciam um ID por Bluetooth; o celular mede a força do sinal e calcula onde está."

## 6. Como a gente calcula (1:30)
Percorrer os quatro passos, de preferência apontando a planta com 4 beacons e o celular no centro.
1. Mediana do RSSI nos últimos 3 s por beacon.
2. Modelo log-distância, calibrado com duas leituras (no centro e encostado).
3. Multilateração por mínimos quadrados ponderados (3 ou mais beacons).
4. Limite de velocidade para suavizar.
> "O sinal de rádio é ruidoso. Por isso usamos a mediana e pesamos mais os beacons mais próximos."

## 7. O aplicativo (1:00)
Observador, âncora, locais salvos e rastreio por UWB. Mencionar iOS (SwiftUI) e Android (Kotlin) com a mesma lógica.
Se der, **fazer uma demonstração rápida** com o app aberto (ver "Plano B" abaixo).

## 8. Arquitetura de ponta a ponta (2:00)
Visão geral com **duas pilhas separadas**. Não existe seta entre elas: o que as une é só a origem do sinal, na sala.
- **Na sala:** 4 beacons ESP32 só anunciam o ID por BLE. Dois aparelhos ouvem: o **celular**, que **calcula a posição no próprio aparelho**, e o **coletor ESP32**, que só mede o RSSI bruto, sem calcular posição.
- **Pilha operacional (nuvem, Railway):** o celular envia leituras e posição por **HTTPS** (chave `X-API-Key`) para a API FastAPI. O coletor publica o RSSI por **MQTT** no Mosquitto, e um consumidor dentro da própria API grava no mesmo PostgreSQL. O mapa ao vivo (SSE) e o Grafana leem dali. **Esta pilha não passa pelo ML.**
- **Demo de ML (Docker local):** um produtor MQTT simulado alimenta o Mosquitto, o consumidor agrupa em janelas de 3 s no PostgreSQL, e a Random Forest, carregada do MLflow, prevê a posição no servidor, exibida na API /ml e no dashboard.
> "Aqui o celular calcula sozinho. Na demo de ML, quem prevê é o servidor."

## 9. Como coletamos os dados (1:00)
Vídeo de 10 s da coleta em sala (arquivo `video-coleta.mp4`, na mesma pasta do `slides.html`). Clique no vídeo para tocar; ele está sem som.
- Cada **gravação** é feita parada num **ponto com posição (x, y) conhecida**, por um tempo fixo (1 a 60 min), para todos os pontos terem a mesma quantidade de dados.
- O app grava **todo anúncio recebido** com o RSSI, o ID do beacon e os sensores do celular, em **CSV + JSON de metadados**.
- Números: **67 gravações** rotuladas; treino em **25/11** e teste em **26/11**; mais **6 rotas de caminhada** com os beacons.
> "Esse é o dado que alimenta o treino. Sem posição real conhecida, não dá para medir o erro."

## 10. Do dado rotulado à previsão (2:00)
Zoom na demo de ML, em três blocos.
- **01 Entrada:** produtor simulado → Mosquitto (tópico `tracker/+/ml-readings`) → consumidor (valida, ignora evento repetido, manda inválidos para a dead letter) → PostgreSQL, com mediana do RSSI por beacon em janelas de 3 s.
- **02 Treinamento:** o **Dataset D1 são arquivos** das 67 gravações rotuladas, não o banco. O Airflow (DAG `trackerapp_training_data`) prepara as partições; o treino compara KNN, CART, Random Forest e Ridge com Grid Search e 5 folds por gravação; o MLflow guarda os experimentos. **O treino registra experimentos, não promove um modelo novo para servir.**
- **03 Inferência:** o pipeline (DAG `trackerapp_ml_batch`: `check_model`, `process_windows`, `report_operation`) usa a Random Forest de referência, um **pacote já verificado que o MLflow registra sem novo treino**, e a API /ml devolve as coordenadas para o dashboard.

## 11. Local ou no servidor (1:30)
Os dois jeitos de obter uma posição, lado a lado.
- **Tudo no celular (sem rede):** beacons anunciam → o celular mede o RSSI → **calcula (x, y)** → desenha o **mapa na própria tela** (tela do Observador: beacons, anéis de distância e o ponto do usuário). Nada disso depende de API ou internet.
- **No servidor (demo de ML):** leituras chegam por MQTT → o consumidor agrupa em janelas de 3 s → a Random Forest prevê (x, y) → API /ml e dashboard.
- **Opcional:** o app também **envia o resultado** à API por HTTPS (`/sightings` e `/fixes`). É esse envio que alimenta o **mapa ao vivo web** e o Grafana. Se a API estiver fora do ar, o mapa do celular continua funcionando.
- As pilhas são separadas: o ML ainda roda só na demo. O servidor recalcula a distância a partir do RSSI nas leituras enviadas por `/sightings`.

## 12. Docker (1:00)
Dois comandos, dois ambientes. No slide, cada serviço aparece como um chip com a porta.
- `docker compose up --build`: PostgreSQL 16, Mosquitto 2.0, API (:8000), mapa (:3001), Grafana (:3000).
- `./demo.ps1 -TrainingData -KeepRunning`: MLflow (:25000), API com /ml e dashboard (:28000), consumidor e produtor MQTT, Airflow 3.1 (:28080).
> "Versões e imagens fixadas: quem avalia sobe o mesmo ambiente e reproduz o resultado."
**Obs.:** a demo de ML roda pelo `demo.ps1` (Windows, PowerShell e Python 3.12) e precisa do pacote privado `bluepoint-insumos-avaliacao.zip`. Isso aparece no slide de limitações.

## 13. MLflow e Airflow (1:00)
- **Airflow** orquestra: DAG `trackerapp_training_data` (preparo, verificação, busca) e `trackerapp_ml_batch` (check_model, process_windows, report_operation).
- **MLflow** guarda experimentos, modelo registrado com assinatura de 4 colunas de RSSI e métricas de referência.

## 14. Por que essas escolhas (1:30)
As seis decisões técnicas principais, com o motivo de cada uma.
- **BLE:** baixo custo por placa e presente em praticamente todo celular. UWB é mais preciso, mas exige hardware dedicado; aqui ele só serve para achar outro celular.
- **Mediana de 3 s:** o RSSI é ruidoso. A mediana ignora picos isolados (o desvio cai de cerca de 6,3 dB entre leituras para 4,8 dB entre medianas de janela) e um beacon ouvido muitas vezes não pesa mais que os outros.
- **Distância calculada na API:** o servidor ignora a distância que o celular manda e recalcula pelo RSSI, então todos os aparelhos usam o mesmo modelo log-distância.
- **Validação cruzada por gravação:** janelas seguidas da mesma gravação são quase iguais. Se elas caíssem dos dois lados de um fold, o erro sairia otimista (vazamento). Por isso os 5 folds separam gravações inteiras.
- **Random Forest:** teve a menor média de erro na validação cruzada (1,840 m) entre k-NN, CART, Random Forest e Ridge.
- **Regressão de x, y (e não classificação por ponto):** os nomes dos pontos mudam entre protocolos e as marcas de caminhada não coincidem com a grade. Prever coordenadas permite medir o erro em metros nos dois cenários.

## 15. Inovação (1:00)
Separar o que é do usuário e o que é da coleta.
- **No posicionamento:** calibração com duas leituras, multilateração robusta, ID que atravessa plataformas, mesma lógica em Swift e Kotlin.
- **Na coleta:** captura de posições por realidade aumentada para gerar o gabarito do erro, coletor de fingerprint rotulado, upload que retoma, replay offline, pipeline reproduzível.

## 16. A aplicação funcionando (1:00)
Slide reservado para o **vídeo da aplicação**. Por enquanto o quadro está vazio. Para inserir, abra `slides.html`, procure o comentário "Para inserir o vídeo" no slide 16 e troque o conteúdo do quadro por uma tag `<video>`.
Sugestão de fala enquanto o vídeo roda: apontar o ponto azul se movendo, os anéis de distância e os beacons em coral. Se não houver vídeo, fazer a demonstração ao vivo ou mostrar o mapa ao vivo.

## 17. O que ainda limita (1:30)
Exigido pela disciplina: discutir as limitações. Falar com franqueza, sem pedir desculpas.
- **Um iPhone, uma sala:** treino e teste usam o mesmo aparelho, a mesma sala e os mesmos pontos, separados por dia. Não há validação em outros aparelhos nem em outros ambientes.
- **ESP32 fora do ML:** o coletor ESP32 publica em `tracker/<nó>/sightings`, com outro formato. O ML assina `tracker/+/ml-readings`, então na demo quem alimenta o modelo é um produtor simulado.
- **Modelo fixo:** a DAG de treino compara os modelos e registra os experimentos no MLflow, mas não promove um modelo novo. O modelo em uso é a Random Forest já verificada.
- **Calibração única:** o modelo de distância usa um só ajuste para todos os beacons; placas que leem alguns dB diferentes puxam a posição.
- **App aberto no iOS:** o iOS não escaneia BLE em segundo plano sem o modo específico, então a tela precisa ficar aberta.
- **Demo só no Windows:** o `demo.ps1` exige Windows, PowerShell e Python 3.12, e os dados de treino ficam no pacote privado. As DAGs também são disparadas manualmente.
Se perguntarem sobre precisão, usar os números da seção "Se perguntarem".

## 18. Próximos passos (0:30)
Validar em outros aparelhos e ambientes (e UWB no Android), calibrar por beacon, coletar fingerprint andando, AR no Android.

## 19. Encerramento (0:30)
Agradecer, mostrar o link do mapa ao vivo e abrir para perguntas.

---

## Se perguntarem (preparação interna)
Estes números **não estão nos slides**. Use só se perguntarem e deixem claro o contexto do teste.
- **Qual a precisão?** No teste estático (551 janelas), a Random Forest teve erro médio de **1,57 m** contra 1,91 m da referência pelo centro. Andando (54 marcas), o erro ficou entre **2,2 e 2,5 m**. Foi no mesmo iPhone, na mesma sala e nos mesmos pontos, com o conjunto de teste já explorado: não prova precisão uniforme de 1 m (o erro por ponto varia de 0,49 a 2,55 m).
- **Por que BLE e não UWB?** BLE tem baixo custo e está em quase todo celular. UWB é mais preciso, mas exige hardware dedicado. Usamos UWB só para encontrar outro celular.
- **O UWB funciona?** Em testes manuais com dois iPhones, sim, com erro de distância abaixo de 30 cm. No Android não foi testado em hardware.
- **Por que a distância é calculada no servidor?** Para todos os aparelhos usarem o mesmo modelo log-distância.
- **E a privacidade?** O app envia o ID do observador, o RSSI e a posição à API com chave de API. Vale definir isso antes de uma implantação real.

## Plano B (demonstração)
- Se a internet falhar: use o PDF do deck (Ctrl/Cmd+P no `slides.html`, "Salvar como PDF", sem margens, fundos gráficos ligados) e capturas de tela do mapa ao vivo.
- Se o app não conectar aos beacons: mostrar o mapa ao vivo (link no último slide) e o painel do Grafana.
- Se a demo de ML não subir: mostrar o dashboard salvo e os notebooks em `notebooks/ml/`.

## Como apresentar o deck
Abra `apresentacao/slides.html` no Chrome. Setas, espaço e PageUp/PageDown trocam de slide; F11 para tela cheia. Precisa de internet só para carregar as fontes. Para PDF: imprimir, "Salvar como PDF", margens "Nenhuma" e "Gráficos de segundo plano" ligado.
