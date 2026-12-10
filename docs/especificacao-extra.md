# Especificação extra: o que foi feito

Este documento acompanha, item por item, as sugestões da especificação extra do projeto (orientação sobre o
artigo de Wichmann [2022]) e diz o que foi medido, com quais dados e onde está cada resultado.

As medições usam a **base D2**: 50 gravações estáticas de 60 s, feitas com um Pixel 6a numa área de
10 × 5 m da mesma sala da D1 (que cobria 5 × 5 m). Há uma gravação por marca no chão, numa grade de 1 m, e um beacon ESP32 em cada canto. Salvo indicação, os números são o erro
euclidiano médio no **holdout espacial**: 10 posições que nenhum modelo viu no treino. Para comparação, o centro
da área (sem usar o sinal) dá 3,24 m.

| # | Sugestão | Situação | Resultado principal |
|---|---|---|---|
| 1 | BLE × Wi-Fi no mesmo percurso | Não medido (sem dados de Wi-Fi) | Protocolo proposto |
| 2 | Complexidade do algoritmo com os mesmos beacons | **Feito** | 4,22 m (sinal mais forte) → ~2,6 m (trilateração e kNN) |
| 3 | Quantidade de beacons (4, 3, 2, 1): custo × precisão | **Feito** | ~0,1 m a mais por beacon retirado (com cobertura informada) |
| 4 | Mais de um aparelho | **Parcial** (iPhone da D1 × Pixel da D2, mesma sala com áreas diferentes) | Comparação descritiva: o Pixel recebe 8× menos leituras por beacon |
| 5 | Interferência | Não medido (sem fontes controladas) | Protocolo proposto |
| 6 | Tempo até um destino com e sem o sistema | Não medido | Protocolo proposto |
| 7a | Filtro de Kalman ou de partículas, antes e depois | **Feito (Kalman)**; partículas não | 2,57 → 1,80 m (−30%), com q escolhido por CV no treino |
| 7b | Por onde os visitantes passam e quanto tempo ficam | Não medido (a D2 é estática) | Protocolo proposto |
| 7c | Detecção de aglomeração em tempo real | Não medido | Protocolo proposto |
| 7d | Pontos de referência marcados no chão | **Feito** | Todas as métricas em metros usam as marcas |
| 7e | Repetir cada medição de 20 a 30 vezes | **Parcial** | 20 janelas consecutivas de 3 s de uma única gravação por marca |
| 7f | Registrar os dispositivos usados | **Feito** | Aparelho, sistema e calibração no JSON de cada gravação |

## Onde está

- **Código:** `applications/ml/ml_demo/d2_extras.py`, que usa o preparo e os modelos de `ml_demo/d2.py`.
- **Notebook:** [`notebooks/ml/experimentos-extras-d2.ipynb`](../notebooks/ml/experimentos-extras-d2.ipynb), que
  reproduz todas as tabelas e figuras abaixo (`python notebooks/ml/reproduce.py --notebook extras-d2`).
- **MLflow:** experimento *BluePoint D2 - Fatores de projeto*, registrado pela DAG `trackerapp_d2_pipeline` ou
  por `python -m ml_demo.d2_service all`.
- **Relatório:** [`docs/Projeto_ML_Grupo4.pdf`](Projeto_ML_Grupo4.pdf), Seção 9 ("Fatores de projeto do sistema de
  localização"), e um resumo na Seção 4.6 de [`docs/Projeto_Embarcados_Grupo4.pdf`](Projeto_Embarcados_Grupo4.pdf).
- **Figuras:** `docs/relatorio-ml/figuras/d2-algoritmos.png`, `d2-beacons.png`, `d2-kalman.png` e `d2-aparelhos.png`.

## 2. Complexidade do algoritmo com os mesmos beacons

Mesmas janelas de 3 s, mesmos quatro beacons e mesmo holdout para todos os métodos:

| Método | Holdout (m) | p90 (m) | LOPO (m) |
|---|---|---|---|
| Sinal mais forte (proximidade) | 4,219 | 7,071 | 4,363 |
| Trilateração, calibração ajustada nos dados (A = −70,9 dBm, n = 1,00) | 3,124 | 5,800 | 3,144 |
| Fingerprinting 1-NN | 3,174 | 5,385 | 3,119 |
| Trilateração, calibração do aplicativo (A = −68,1 dBm, n = 2) | 2,564 | 4,743 | 2,604 |
| Fingerprinting kNN (k = 7) | 2,616 | 4,345 | 2,461 |
| Fingerprinting kNN ponderado (k = 7) | 2,598 | 4,195 | 2,453 |
| Random Forest (modelo campeão, referência) | 2,567 | 4,174 | 2,330 |

- Só trocar o algoritmo leva o erro de 4,2 para cerca de 2,5 m. Essa diferença é maior que a variação entre os modelos de ML
  (2,57–2,85 m), o que corrobora van Haute et al. [2016]: a complexidade do algoritmo pesa tanto quanto a
  tecnologia.
- O sinal mais forte é pior que não usar o sinal: com os beacons nos cantos, ele só devolve cantos.
- A trilateração com a calibração do aplicativo (n = 2) empata com o kNN. A calibração "correta", ajustada aos
  dados (n ≈ 1), piora: com n pequeno, 1 dB vira metros, e o n = 2 funciona como regularização em direção ao
  centro.
- O 1-NN é muito pior que o kNN com 7 vizinhos, porque a média entre vizinhos filtra o ruído do RSSI. Ponderar
  os vizinhos pela distância quase não muda o resultado.

## 3. Quantidade de beacons: custo × precisão

A Random Forest foi treinada com todas as 15 combinações de 4, 3, 2 e 1 beacon, com o mesmo holdout e os mesmos folds.

| Beacons | Combinações | Erro médio das combinações (m) | Janelas de teste usadas (de 200) |
|---|---|---|---|
| 4 | 1 | 2,567 | 200 |
| 3 | 4 | 2,657 | 200 |
| 2 | 6 | 2,781 | 198–200 |
| 1 | 4 | 2,936 | 175–195 (93,5% em média) |

Cada combinação é avaliada só nas janelas que veem ao menos um de seus beacons (as outras não têm
informação). Por isso as médias com 1 beacon excluem as janelas mais difíceis e são um pouco otimistas.

- A degradação é gradual: cada beacon retirado custa cerca de 0,1 m. Mesmo um beacon só ainda vence o centro
  (3,24 m).
- O melhor trio empata com os quatro beacons. O melhor par (os dois beacons de x = 10) fica a 0,08 m.
- A trilateração é mais sensível: com três beacons ela piora para 3,22–3,52 m e com menos de três não funciona.
- Com a qualidade atual do sinal, densificar beacons compensa pouco. Mais leituras por janela ajudam mais
  (ver item 7a).

## 4. Mais de um aparelho

A D2 tem um único aparelho. Para medir a variação entre aparelhos, comparamos o sinal recebido pelo iPhone 16 Pro
Max da D1 com o do Pixel 6a da D2. Os beacons são os mesmos e o contrato de janelas também.

| Aparelho | Leituras/s por beacon | Leituras por janela | Janelas com 4 beacons | σ entre janelas (dB) | n ajustado |
|---|---|---|---|---|---|
| iPhone 16 Pro Max (D1, iOS) | 5,82 | 68,0 | 98,7% | 3,63 | 0,86 |
| Pixel 6a (D2, Android) | 0,71 | 8,5 | 75,7% | 7,18 | 0,95 |

- A taxa de recepção é oito vezes menor no Android. O decaimento do sinal com a distância é igualmente fraco
  nos dois (n ≈ 0,9).
- Com a Random Forest, a fração com erro de até 1 m é de 29% na D1 e de 3% na D2. A menor taxa de recepção é uma
  explicação plausível para parte dessa diferença, mas **não demonstrada**: entre as bases mudaram ao mesmo tempo
  o aparelho, a posição dos beacons, a área coberta e o protocolo de teste (outro dia na D1, posições
  inéditas na D2).
- Por isso a comparação é apenas descritiva e o item fica como parcial. Falta o experimento sugerido: vários
  celulares nas mesmas marcas.
- Consequência prática: um modelo por base. A API usa um roteador de preditores que serve o modelo D1
  às gravações D1 e o modelo D2 às gravações D2.

## 7a. Filtro de Kalman no RSSI bruto (antes e depois)

Filtro de Kalman escalar com modelo de passeio aleatório, aplicado de forma causal por gravação e beacon antes da
mesma agregação e da mesma Random Forest. Para não escolher o filtro olhando o teste, o RSSI bruto e cinco valores
de q foram comparados na validação cruzada agrupada (só nas 40 posições de treino). A variante de menor erro de CV
foi a escolhida, e o holdout foi lido uma única vez, para ela. As outras linhas do holdout só ilustram a tendência.

| Entrada | σ entre janelas (dB) | CV no treino (m) | Holdout: média (m) | Holdout: p90 (m) |
|---|---|---|---|---|
| RSSI bruto | 7,18 | 2,301 | 2,567 | 4,174 |
| Kalman q = 2 | 6,23 | 2,027 | 2,305 | 3,584 |
| Kalman q = 0,5 | 5,95 | 1,898 | 2,170 | 3,436 |
| Kalman q = 0,2 | 5,81 | 1,784 | 2,051 | 3,305 |
| **Kalman q = 0,05 (escolhida pela CV)** | 5,67 | **1,720** | **1,802** | **2,707** |
| Kalman q = 0,01 | 5,61 | 1,730 | 1,833 | 2,746 |

- É a maior melhoria do projeto: erro −30% e fração com erro até 2 m de 34% para 61%. A escolha por CV deu o
  mesmo q = 0,05 que tinha o menor erro no holdout, então o resultado não depende de ter olhado o teste.
- O ganho vem da memória longa. O erro cai ao longo da gravação: 2,23 m nos primeiros 15 s e 1,49 m nos
  últimos 15 s. Apenas alongar a janela ajuda bem menos (janelas de 10 s: 2,47 m).
- **Ressalva:** em movimento, essa memória vira atraso. Por isso o modelo servido continua com o contrato de 3 s.
  O próximo passo é um Kalman com modelo de movimento, ou com q adaptativo (pequeno em repouso, segundo o
  acelerômetro), validado em caminhadas.
- O filtro de partículas não foi implementado. Ele só se justifica com um modelo de movimento e caminhadas para
  avaliá-lo, e a D2 é estática.

## 7d–7f. Verdade de referência, repetições e dispositivos

- **Marcas no chão:** cada gravação da D2 foi feita sobre uma marca de uma grade de 1 m. A coordenada da marca,
  registrada no JSON, é a verdade de todos os erros em metros.
- **Repetições (parcial):** cada marca tem 60 s de gravação, divididos em 20 medições de 3 s (as janelas). O número
  está na faixa de 20 a 30, mas as 20 medições são consecutivas, de uma única gravação por ponto. Não são visitas
  independentes à marca e não capturam a variação entre dias, orientações ou reposicionamentos. Por isso toda
  validação é agrupada por posição. Para atender por completo, é preciso gravar cada marca várias vezes, em
  momentos diferentes.
- **Dispositivos:** o JSON de cada gravação registra o aparelho, o sistema operacional, as posições dos beacons e a
  calibração do aplicativo. Todo resultado identifica os dispositivos usados.

## Itens não medidos e protocolos propostos

A D2 não tem varreduras de Wi-Fi nem fontes de interferência controladas, e é estática (sem visitantes nem
caminhadas). Para a próxima coleta:

| # | Item | Protocolo proposto |
|---|---|---|
| 1 | BLE × Wi-Fi | Coletar RSSI de BLE e de Wi-Fi ao mesmo tempo, num percurso fixo com marcas no chão na área da mostra, e comparar o erro médio em metros com os mesmos modelos. |
| 5 | Interferência | Repetir uma subgrade de 10 marcas com e sem cada fonte (objetos metálicos, telas, roteador, micro-ondas, pessoas concentradas), em ordem ABAB, para não confundir o efeito com a deriva do sinal ao longo do tempo. |
| 6 | Tempo até o destino | Cronometrar visitantes até destinos sorteados, com e sem o aplicativo, alternando a ordem entre participantes. |
| 7a | Filtro de partículas | Comparar Kalman e partículas, antes e depois da filtragem, em caminhadas com marcas no chão. |
| 7b | Trajetórias e permanência | Agregar as previsões de cada visitante em células de cerca de 5 × 5 m (resolução compatível com o erro atual) e medir o tempo em cada célula. |
| 7c | Aglomeração | Contar aparelhos distintos por célula em janelas deslizantes, a partir das mesmas previsões. |
| 4 | Vários aparelhos | Convidar visitantes a gravar as mesmas marcas com seus celulares e registrar modelo e sistema de cada um, como já é feito no JSON. |

## Referências

- Van Haute, T. et al. (2016). Performance analysis of multiple indoor positioning systems in a healthcare
  environment. *International Journal of Health Geographics*, 15:7.
- Wichmann, J. (2022). Indoor positioning systems in hospitals: a scoping review. *Digital Health*, 8:1–20.
- Kalman, R. E. (1960). A new approach to linear filtering and prediction problems. *Journal of Basic
  Engineering*, 82(1):35–45.
