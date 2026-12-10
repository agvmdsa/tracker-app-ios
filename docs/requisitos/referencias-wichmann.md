# Referências citadas por Wichmann (2022) e por Wichmann e Leyer (2021)

Lista completa das referências dos dois artigos em `docs/requisitos/`, com a minha avaliação de quais vale citar no artigo de Aprendizado de Máquina (**ML**) e no relatório de Sistemas Embarcados (**Emb**).

- **⭐⭐**: eu colocaria.
- **⭐**: vale considerar, se houver espaço ou se o tema surgir no texto.
- **Sem estrela**: não serve para os dois documentos (metodologia, outra tecnologia ou fora do tema).

**Cuidados antes de citar**

- **Fonte dos dados:** a tecnologia, o método e o erro dos estudos vêm das Tabelas 2 e 3 e dos apêndices de Wichmann (2022). Eu não li os artigos originais, porque a rede está bloqueada no ambiente em que trabalho. Até alguém ler o original, escreva "segundo Wichmann [2022]". Se colocarem os PDFs em `docs/requisitos/`, eu leio e cito direto.
- **Métricas autodeclaradas:** a revisão avisa que a precisão (em %) é autodeclarada por cada estudo, com critérios próprios. Os números não são comparáveis entre si nem com os do BluePoint.
- **Correções:**
  - Zafari et al. (2019) tem três autores: Zafari, Gkelias e Leung. A revisão omite Gkelias.
  - Calderoni et al. (2015) é RFID, não BLE.
  - Konecny et al. (2018) é infravermelho, não RF.
  - O estudo de Stisen et al. (2016) trata do reconhecimento de fases de tarefas, não de localização pura.

## Resumo: o que eu colocaria

Os números entre colchetes (rev. N) são os da lista de referências da revisão de 2022.

| Destino | Referência | Onde entra |
|---|---|---|
| ML e Emb | van Haute et al. (2016) [rev. 53] | Trabalhos relacionados e Discussão: comparação de tecnologias e algoritmos no mesmo ambiente; frase "algoritmo > tecnologia" |
| ML e Emb | Liu et al. (2007) [rev. 28] | Métricas: acurácia × precisão (CDF) |
| ML | Ramezani et al. (2019) [rev. 5] | Random Forest em BLE num hospital |
| ML | Shipkovenski et al. (2020) [rev. 54] | kNN ponderado em BLE; próximo passo do nosso k-NN |
| ML | Ho et al. (2017) [rev. 42] e Chu et al. (2019) [rev. 51] | Fontes diretas dos 1,48 m × 3–5 m que o artigo já cita via Wichmann |
| ML e Emb | Li, Yang e Pahlavan (2016) [rev. 40] | Beacons no centro × nos cantos (ML: resíduos; Emb: implantação) |
| Emb | Nguyen et al. (2019) [rev. 48] | Arquitetura IoT com iBeacons em hospital |
| Emb | Rozum, Kufa e Polak (2019) [rev. 35] | Hardware BLE de baixo consumo e modelo log-distância |
| Emb | Yogaprakash e Soh (2013) [rev. 55] | Módulos de baixo custo |
| ML e Emb | Zafari, Gkelias e Leung (2019) [rev. 29] | Já está no Embarcados; no ML, entra como survey de fingerprinting |

## 1. Wichmann (2022), revisão de escopo: 64 referências

### 1.1 Os 38 sistemas de IPS avaliados pela revisão

- **[1]** ⭐ *Emb*. Gouin-Vallerand C and Rousseau S. An indoor navigation platform for seeking Internet of Things devices in large indoor environment. In: Proceedings of the 5th EAI International Conference on Smart Objects and Technologies for Social Good: GOODTECHS 2019 25-27 September 2019, Valencia, Spain. (ed Bujari A, Manzoni P, Forster A, Mota E and Gaggi O), Valencia Spain, 25 09 2019 27 09 2019, pp. 108–113. New York, NY, USA: ACM.
  - Wi-Fi (RSS), fingerprinting e trilateração; 2,20–4,49 m; plataforma para localizar dispositivos IoT.
- **[4]** ⭐ *ML*. Stisen A, Mathisen A, Sorensen SK, et al. Task phase recognition for highly mobile workers in large building complexes. In: 2016 IEEE International Conference on Pervasive Computing and Communications (PerCom): 14-19 March 2016, Sydney, NSW, 3/14/2016 - 3/19/2016, pp. 1–9. Piscataway, NJ: IEEE.
  - Wi-Fi (RSS), centroide ponderado; precisão 89,2%. A revisão atribui a este estudo o resultado "Random Forest superou C4.5, SVM e kNN" (A-3, p. 17). O foco do estudo é reconhecer fases de tarefas, então cite via Wichmann [2022].
- **[5]** ⭐⭐ *ML*. Ramezani R, Zhang W, Xie Z, et al. A combination of indoor localization and wearable sensor-based physical activity recognition to assess older patients undergoing subacute rehabilitation: baseline study results. JMIR Mhealth Uhealth 2019; 7: e14090.
  - BLE (RSS) com classificador Random Forest, para pacientes idosos em reabilitação. Apoia a escolha da floresta em BLE.
- **[6]** ⭐ *ML*. Hsiao C-C, Sung Y-J, Lau S-Y, et al. Towards long-term mobility tracking in NTU hospital’s elder care center. In: IEEE International Conference on Pervasive Computing and Communications workshops (PerCom workshops), 2011: 21-25 March 2011, Seattle, WA, USA, Seattle, WA, USA, 3/21/2011 - 3/25/2011, pp. 649–654. Piscataway, NJ: IEEE.
  - ZigBee (RSS), fingerprinting com kNN e filtro de partículas; 2,3 m. Liga o kNN ao filtro sugerido pelo professor.
- **[7]** ⭐ *ML*. Calderoni L, Ferrara M, Franco A, et al. Indoor localization in a hospital environment using random forest classifiers. Expert Syst Appl 2015; 42: 125–134.
  - Random Forest para localização em hospital (título). Atenção: na tabela da revisão é RFID (RSS), não BLE; precisão 83%.
- **[8]** ⭐ *Emb*. Romme J, van den Heuvel JHC, Dolmans G, et al. Measurement and analysis of UWB radio channel for indoor localization in a hospital environment. In: IEEE International Conference on Ultra-Wideband (ICUWB), 2014: 1-3 Sept. 2014, Paris, France, Paris, France, 9/1/ 2014 - 9/3/2014, pp. 274–279. Piscataway, NJ: IEEE.
  - UWB (tempo de chegada), 0,87 m; caracterização do canal UWB em hospital. Dialoga com o UWB entre celulares do BluePoint.
- **[10]** Aguilar-Garcia A, Fortes S, Colin E, et al. Enhancing RFID indoor localization with cellular technologies. J Wireless Commun Network 2015; 2015: 127.
  - RFID com tecnologias celulares, 1–2 m; outra tecnologia.
- **[12]** ⭐ *ML*. Chriki A, Touati H and Snoussi H. SVM-based indoor localization in Wireless Sensor Networks. In: IWCMC 2017: The 13th International Wireless Communications & Mobile Computing Conference, Valencia, Spain, 6/26/2017 - 6/30/ 2017, pp. 1144–1149. Piscataway, NJ: IEEE.
  - Wi-Fi (RSS), fingerprinting com SVM; precisão 88,38%. SVM como modelo candidato para trabalhos futuros.
- **[14]** ⭐ *Emb*. Karimpour N, Karaduman B, Ural A, et al. IoT based Hand Hygiene Compliance Monitoring. In: 2019 International Symposium on Networks, Computers and Communications (ISNCC), Istanbul, Turkey, 6/18/2019 - 6/20/2019, pp. 1–6: IEEE.
  - BLE (RSS), trilateração e proximidade; 92%; monitoramento IoT de higiene das mãos. Exemplo de IoT com BLE em hospital.
- **[15]** ⭐ *ML*. Mathisen A, Krogh Sorensen S, Stisen A, et al. A comparative analysis of Indoor WiFi Positioning at a large building complex. In: 2016 International Conference on Indoor Positioning and Indoor Navigation (IPIN): 4-7 October 2016, Alcalá de Henares, Madrid, Spain, Alcala de Henares, Spain, 10/4/2016 - 10/7/2016, pp. 1–8. Piscataway, NJ: IEEE.
  - Wi-Fi (RSS), mapa de rádio com filtro de partículas e filtro temporal; 2,95 m; 95,78%. Análise comparativa; relaciona-se ao filtro sobre o RSSI bruto sugerido pelo professor.
- **[16]** ⭐ *Emb*. van der Ham MFS, Zlatanova S, Verbree E, et al. Real time localization of assets in hospitals using Quuppa Indoor positioning technology. ISPRS Ann. Photogramm. Remote Sens. Spatial Inf. Sci 2016; IV-4/W1: 105–110.
  - BLE por ângulo (AoA, Quuppa); 0,5 m; 70%. Relata que a reflexão em telas de computador piora o desempenho: limitação de interferência.
- **[17]** ⭐ *Emb*. Konecny J, Prauzek M, Martinek R, et al. Real-time Patient Localization in Urgent Care: System Design and Hardware Perspective. In: 2018 IEEE 20th International Conference on e-Health Networking, Applications and Services (Healthcom): 17-20 Sept. 2018, Ostrava, 9/17/2018 - 9/20/ 2018, pp. 1–5. Piscataway, NJ: IEEE.
  - Projeto de sistema e hardware para localizar pacientes em urgência. Atenção: a tecnologia é infravermelho, não RF.
- **[32]** Hou Y, Yang X and Abbasi QH. Efficient AoA-based wireless indoor localization for hospital outpatients using Mobile devices. Sensors (Basel) 2018; 18. Article No.: 3698.
  - Wi-Fi por ângulo (AoA), 2,5 m; outra técnica.
- **[33]** ⭐ *ML*. Anagnostopoulos GG and Deriaz M. Accuracy enhancements in indoor localization with the weighted average technique. In: 2014 8th International Conference on Sensor Technologies and Applications. (ed Saarelainen T, Karnapke R and Virk MS), November 16-20. Lisbon, Portugal: IARA XPS Press.
  - BLE (RSS) com média ponderada; 0,97 m. Parente do kNN ponderado.
- **[34]** ⭐ *ML*. Bao Q-w, Papachristou C and Wolff F. An Indoor Navigation and Localization System. In: Proceedings of the 2019 IEEE National Aerospace and Electronics Conference (NAECON), Dayton, OH, USA, 7/15/2019 - 7/19/2019, pp. 533–540. [Piscataway, NJ]: IEEE.
  - Wi-Fi, fingerprinting com kNN e estimativa de passada (PDR); 2,31 m; 88%. Fusão inercial, como em Murata et al.
- **[35]** ⭐⭐ *Emb*. Rozum S, Kufa J and Polak L. Bluetooth Low Power Portable Indoor Positioning System Using SIMO Approach. In: 2019 42nd International Conference on Telecommunications and Signal Processing, TSP: July 01-03, 2019, Budapest, Hungary, Budapest, Hungary, 7/1/2019 - 7/3/2019, pp. 228–231. [Piscataway, NJ]: IEEE.
  - Sistema BLE portátil de baixo consumo, com modelo log-distância e marcação de tempo por ZigBee; 0,92 m. Hardware e energia; usa o mesmo modelo de propagação do BluePoint.
- **[36]** Anagnostopoulos GG and Deriaz M. Automatic switching between indoor and outdoor position providers. In: 2015 International Conference on Indoor Positioning and Indoor Navigation (IPIN): 13-16 Oct. 2015, Banff, Alberta, Canada, Banff, AB, Canada, 10/13/2015 - 10/16/2015, pp. 1–6. Piscataway, NJ: IEEE.
  - BLE, 5–14,99 m; troca entre posicionamento interno e externo.
- **[37]** ⭐ *Emb*. Kanan R and Elhassan O. A combined batteryless radio and WiFi indoor positioning for hospital nursing. J Commun Softw Syst 2017; 12: 34.
  - Rádio sem bateria combinado com Wi-Fi para enfermagem; 2–3 m. Tema de energia.
- **[38]** Wille C, Marx T and Maciak A. A Mobile prototype for clinical emergency calls. In: Hutchison D, Kanade T and Kittler J (eds) Design, user experience, and usability. Health, learning, playing, cultural, and cross-cultural user experience: second international conference, DUXU 2013, held as part of HCI international 2013, Las Vegas, NV, USA, July 21-26, 2013, proceedings, part II. Berlin/Heidelberg: Springer Berlin Heidelberg, 2013, pp.480–487.
  - Protótipo de chamadas de emergência com Wi-Fi; pouco técnico.
- **[39]** Lee S-w, Cheng S-y, Hsu J-j, et al. Emergency Care Management with Location-Aware Services. In: Pervasive Health Conference and Workshops, 2006: Nov. 29, 2006 Dec. 1, 2006, Innsbruck, Austria, Innsbruck, Austria, 11/29/ 2006 - 12/1/2006, pp. 1–6. Piscataway, NJ: IEEE Operations Center.
  - RFID em emergência (2006).
- **[40]** ⭐⭐ *Ambos*. Li Z, Yang Y and Pahlavan K. Using iBeacon for newborns localization in hospitals. In: 2016 10th International Symposium on Medical Information and Communication Technology (ISMICT): Worcester, Massachusetts, USA, March 20-23, 2016, Worcester, MA, USA, 3/20/2016 - 3/ 23/2016, pp. 1–5. Piscataway, NJ: IEEE.
  - iBeacons para localizar recém-nascidos; 1,29 m. Fonte da recomendação de instalar os beacons perto do centro da sala, e não nos cantos. O artigo de ML já usa a ideia, citando Wichmann; no Embarcados, entra na implantação dos beacons.
- **[41]** ⭐ *Emb*. Ku W-Y, Liou Y-S, Yang C-Y, et al. The study of the indoor positioning based on smart wearable technologies. In: 2016 IEEE International Conference on Signal and Image Processing, ICSIP: August 13-15, 2016, Beijing, China, Beijing, China, 8/13/2016 - 8/15/2016, pp. 646–649. Piscataway, NJ: IEEE.
  - BLE por sinal mais forte e aceleração, com vestíveis; 88,24%. Relata dependência da direção da antena.
- **[42]** ⭐⭐ *ML*. Ho T-W, Tsai C-J, Hsu C-C, et al. Indoor navigation and physician-patient communication in emergency department. In: Proceedings of the 3rd International Conference on Communication and Information Processing - ICCIP ’17. (ed Ben-Othman J, Gang F, Liu J-S and Arai M), Tokyo, Japan, 24.11.2017 - 26.11.2017, pp. 92–98. New York, New York, USA: ACM Press.
  - BLE (RSS) com fingerprinting; 1,48 m. É a fonte dos 1,48 m já citados no artigo.
- **[43]** Yoo S, Jung SY, Kim S, et al. A personalized mobile patient guide system for a patient-centered smart hospital: lessons learned from a usability test and satisfaction survey in a tertiary university hospital. Int J Med Inform 2016; 91: 20–30.
  - BLE com fingerprinting; 5,48 m; 67,4%; foco em usabilidade.
- **[44]** Aoki R, Yamamoto H and Yamazaki K. Android-based navigation system for elderly people in hospital. In: 16th International Conference on Advanced Communication Technology (ICACT), 2014: 16-19 Feb. 2014, Phoenix Park, PyeongChang, Korea (South) ; proceeding, Pyeongchang, Korea (South), 2/16/2014 - 2/19/2014, pp. 371–377. Piscataway, NJ: IEEE.
  - Wi-Fi com PDR para idosos; 93,3%; foco em navegação.
- **[45]** ⭐ *Emb*. Huang B-C, Hsu J, Chu ET-H, et al. ARBIN: augmented reality based indoor navigation system. Sensors (Basel) 2020; 20. Article No.: 5890.
  - BLE por distância; 3–5 m; realidade aumentada. Relata interferência em celulares com antena Bluetooth ruim, ligada à variação entre aparelhos.
- **[46]** Silva PMMA, Paralta M, Caldeirinha R, et al. Traceme— indoor real-time location system. In: 35th Annual Conference of IEEE Industrial Electronics, 2009: IECON ’09; 3-5 Nov. 2009, Alfandega Congress Center, Porto, Portugal; proceedings, Porto, 11/3/2009 - 11/5/2009, pp. 2721–2725. Piscataway, NJ: IEEE.
  - RFID (2009).
- **[47]** ⭐ *ML*. van Woensel W, Roy PC, Abidi SSR, et al. Indoor location identification of patients for directing virtual care: an AI approach using machine learning and knowledge-based methods. Artif Intell Med 2020; 108: 101931.
  - BLE por proximidade com aprendizado de máquina, árvore de decisão e regras semânticas; 87,70%. Classifica o cômodo; serve de contraste com a nossa regressão de x/y em metros.
- **[48]** ⭐⭐ *Emb*. Nguyen QH, Johnson P, Nguyen TT, et al. A novel architecture using iBeacons for localization and tracking of people within healthcare environment. In: GIoTS, Global IoT Summit: 2019 Global IoT Summit proceedings Aarhus, 17-21 June 2019, Aarhus, Denmark, 6/17/2019 - 6/21/2019, pp. 1–6. Piscataway, NJ: IEEE.
  - Arquitetura IoT com iBeacons e mínimos quadrados para rastrear pessoas em hospital; 0,125–0,37 m. Paralelo com a arquitetura ESP32, MQTT e API.
- **[49]** ⭐ *ML*. Lin X-Y, Ho T-W, Fang C-C, et al. A mobile indoor positioning system based on iBeacon technology. Conf Proc IEEE Eng Med Biol Soc 2015; 2015: 4970–4973.
  - BLE por sinal mais forte; 3–5 m; 97,22%. Mesma estratégia da nossa referência "beacon mais forte".
- **[50]** ⭐ *ML*. Lu C-H, Kuo H-H, Hsiao C-W, et al. Localization with WLAN on smartphones in hospitals. In: IEEE 15th International Conference on e-Health Networking, Applications & Services (Healthcom), 2013: 9-12 Oct. 2013, Lisbon, Portugal; [including workshops, Lisbon, Portugal, 10/9/2013 - 10/12/2013, pp. 534–538. Piscataway, NJ: IEEE.
  - Wi-Fi (RSS), fingerprinting com kNN em smartphones; 3,73 m; 94,25%.
- **[51]** ⭐⭐ *ML*. Chu ET-H, Wang S-C, Chang C-C, et al. WPIN: A waypointbased indoor navigation system. In: 2019 10th International Conference on Indoor Positioning and Indoor Navigation Work-in-Progress Papers, 2019, pp. 187–194.
  - BLE por sinal mais forte; 3–5 m; 82%. É a outra ponta da comparação 1,48 m × 3–5 m já citada.
- **[52]** ⭐ *ML*. Roy PC, van Woensel W, Wilcox A, et al. Mobile Indoor Localization with Bluetooth Beacons in a Pediatric Emergency Department Using Clustering, Rule-Based Classification and High-Level Heuristics. In: Riaäno D, Wilk S and Teije A ten (eds) Artificial Intelligence in Medicine: 17th Conference on Artificial Intelligence in Medicine, AIME 2019, Poznan, Poland, June 26-29, 2019, Proceedings. 1st ed. 2019. Cham: Springer International Publishing; Imprint; Springer, 2019, pp. 216–226.
  - BLE com fingerprinting por "model learning" (agrupamento e classificação por regras) em pronto-socorro pediátrico; 92%.
- **[53]** ⭐⭐ *Ambos*. van Haute T, Poorter Ed, Crombez P, et al. Performance analysis of multiple indoor positioning systems in a healthcare environment. Int J Health Geogr 2016; 15: 7.
  - Comparou Wi-Fi, BLE e ZigBee no mesmo ambiente de saúde (2,68, 3,12 e 3,08 m). Fonte da frase "a complexidade do algoritmo importa mais que a escolha da tecnologia", que o professor citou. ML: apoia a comparação de algoritmos com os mesmos beacons. Embarcados: apoia a escolha do BLE.
- **[54]** ⭐⭐ *ML*. Shipkovenski G, Kalushkov T, Petkov E, et al. A Beacon-Based Indoor Positioning System for Location Tracking of Patients in a Hospital. In: HORA 2020: 2nd International Congress on Human-Computer Interaction, Optimization and Robotic Applications June 26-27, 2020, Turkey proceedings, Ankara, Turkey, 6/26/2020 - 6/28/ 2020, pp. 1–6. Piscataway, NJ: IEEE.
  - BLE com fingerprinting por kNN ponderado para rastrear pacientes. Liga-se ao nosso baseline k-NN, que usa pesos uniformes, e à sugestão de kNN ponderado do professor.
- **[55]** ⭐⭐ *Emb*. Yogaprakash K and Soh W-S. Indoor location tracking using low-cost modules. In: 10th IEEE International Conference on Control and Automation (ICCA), 2013: 12-14 June 2013, Hangzhou, China, Hangzhou, China, 6/12/2013 - 6/14/ 2013, pp. 1778–1783. Piscataway, NJ: IEEE.
  - Rastreamento com módulos de baixo custo; Wi-Fi com kNN; 2,54 m; 72%. Paralelo com o argumento de custo do ESP32 (no ML, vale ⭐ pelo kNN).
- **[56]** Marini G, Gonçalves J, Velloso E, et al. Towards context-free semantic localisation. In: Adjunct Proceedings of the 2019 ACM International Joint Conference on Pervasive and Ubiquitous Computing and Proceedings of the 2019 ACM International Symposium on Wearable Computers. (ed Harle R, Farrahi K and Lane N), London United Kingdom, 09 09 2019 13 09 2019, pp. 584–591. New York, NY, USA: ACM.
  - BLE por proximidade; localização semântica.
- **[57]** ⭐ *ML*. Steele AM, Nourani M, Bopp MM, et al. Patient Activity Monitoring Based on Real-Time Location Data. In: Proceedings, 2019 IEEE International Conference on Bioinformatics and Biomedicine: November 18-21, 2019, San Diego, CA, USA. (ed Yoo I, Bi J and Hu X), San Diego, CA, USA, 11/18/2019 - 11/ 21/2019, pp. 1244–1246. Piscataway, NJ: IEEE.
  - RFID e UWB com classificador Random Forest para monitorar atividade de pacientes; 86,58%.

### 1.2 Surveys e outras referências técnicas

- **[18]** ⭐⭐ *ML*. Wichmann J and Leyer M. Factors influencing the intention of actors in hospitals to use indoor positioning systems: reasoned action approach. J Med Internet Res 2021; 23(10): e28193. http://dx.doi.org/10.2196/28193
  - Wichmann e Leyer (2021): já está no artigo de ML, como motivação na Introdução.
- **[13]** ⭐ *Ambos*. Farid Z, Nordin R and Ismail M. Recent advances in wireless indoor localization techniques and system. J Comput Network Commun 2013; 2013: 1–12.
  - Survey de técnicas de localização sem fio. Alternativa ao Zafari et al. (2019), que já é citado.
- **[28]** ⭐⭐ *Ambos*. Liu H, Darabi H, Banerjee P, et al. Survey of wireless indoor positioning techniques and systems. IEEE Trans Syst Man Cybern C 2007; 37: 1067–1080.
  - Survey clássico. Define acurácia (erro médio) e precisão (distribuição/CDF do erro), as métricas que a revisão adota. No ML, justifica média, mediana, p90 e a CDF; no Embarcados, serve para os conceitos.
- **[29]** ⭐⭐ *Ambos*. Zafari F and Leung KK. A survey of indoor localization systems and technologies. IEEE Commun Surv Tutorials 2019; 21: 2568–2599.
  - Survey de referência. Atenção: a revisão omite o coautor; o correto é Zafari, Gkelias e Leung, como no JMIR e no relatório de Embarcados, que já o cita.
- **[64]** ⭐ *Ambos*. Maghdid HS, Lami IA, Ghafoor KZ, et al. Seamless outdoors-indoors localization solutions on smartphones. ACM Comput. Surv 2016; 48: 1–34.
  - Survey de localização em smartphones entre ambientes externos e internos.
- **[58]** ⭐ *Emb*. Marini G, Tag B, Goncalves J, et al. Measuring mobility and room occupancy in clinical settings: system development and implementation. JMIR Mhealth Uhealth 2020; 8: e19874.
  - BLE por proximidade para medir mobilidade e ocupação de salas. Liga-se à detecção de aglomeração sugerida pelo professor (item 7).
- **[2]** Fang B, Mei G, Yuan X, et al. Visual SLAM for robot navigation in healthcare facility. Pattern Recognit 2021; 113:107822.
  - Navegação de robô por SLAM visual; fora do tema (visão computacional).
- **[3]** Kinasih FMTR, Machbub C, Yulianti L, et al. Centroid-Tracking-Aided Robust Object Detection for Hospital Objects. In: 2020 6th International Conference on Interactive Digital Media (ICIDM), Bandung, Indonesia, 12/ 14/2020 - 12/15/2020, pp. 1–5: IEEE.
  - Detecção de objetos por câmera; fora do tema.
- **[25]** Khanh TT, Hoang Hai T, Nguyen V, et al. The Practice of Cloud-based Navigation System for Indoor Robot. In: Proceedings of the 2020 14th International Conference on Ubiquitous Information Management and Communication (IMCOM): 03-05 January 2020, Taichung, Taiwan, Taichung, Taiwan, 1/3/2020 - 1/5/2020, pp. 1–4. [Piscataway, NJ]: IEEE.
  - Navegação de robô em nuvem; fora do tema.
- **[60]** Hung L-P, Liu C-L, Shih J-Y, et al. An Innovative Assisted Living Technology for Short-Term Memory Training at Home. In: 2019 International Conference on Engineering, Science, and Industrial Applications (ICESI), Tokyo, Japan, 8/22/2019 - 8/24/2019, pp. 1–6. [Piscataway, NJ]: IEEE.
  - Tecnologia assistiva para memória; fora do tema.

### 1.3 Metodologia da revisão, saúde e ilustrações (não servem)

- **[9]** Palabindala V, Pamarthy A and Jonnalagadda NR. Adoption of electronic health records and barriers. J Community Hosp Intern Med Perspect 2016; 6: 32643. *(Prontuário eletrônico; fora do tema.)*
- **[11]** Slight SP, Quinn C, Avery AJ, et al. A qualitative study identifying the cost categories associated with electronic health record implementation in the UK. J Am Med Inform Assoc 2014; 21: e226–e231. *(Custos de prontuário eletrônico; fora do tema.)*
- **[19]** pch.vector. Patients and doctors meeting and waiting in clinic hall. hospital interior illustration with reception, person in wheelchair. for visiting doctor office, medical examination, consultation, https://www.freepik.com/free-vector/patients-doctorsmeeting-waiting-clinic-hall-hospital-interior-illustrationwith-reception-person-wheelchair-visiting-doctor-officemedical-examination-consultation_10173282.htm#page= 1&query=hospital&position=44 (accessed 11 February 2021). *(Ilustração usada na revisão.)*
- **[20]** pch.vector. Tiny people using mobile application with map outdoors, https://www.freepik.com/free-vector/tiny-peopleusing-mobile-application-with-map-outdoors_9650838. htm#page=1&query=navigation&position=2 (accessed 11 February 2021). *(Ilustração usada na revisão.)*
- **[21]** smalllikeart. Wristband, https://www.flaticon.com/free-icon/ wristband_3112042?term=wristband&page=1&position= 1&page=1&position=1&related_id=3112042&origin=search (accessed 11 February 2021). *(Ícone usado na revisão.)*
- **[22]** Maksim. Simple router vector icon, https://stock.adobe.com/ images/id/241944442?as_campaign=Flaticon&as_content= api&as_audience=srp&tduid=e779fcaddb9b13a2e2953cea 777d0b16&as_channel=affiliate&as_campclass=redirect&as_ source=arvato (accessed 11 February 2021). *(Ícone usado na revisão.)*
- **[23]** Arksey H and O’Malley L. Scoping studies: towards a methodological framework. Int J Soc Res Methodol 2005; 8: 19–32. *(Metodologia de revisão de escopo.)*
- **[24]** Munn Z, Peters MDJ, Stern C, et al. Systematic review or scoping review? Guidance for authors when choosing between a systematic or scoping review approach. BMC Med Res Methodol 2018; 18. Article No.: 143. *(Metodologia de revisão de escopo.)*
- **[26]** McHugh ML. Interrater reliability: the kappa statistic. Biochem Med (Zagreb) 2012; 22: 276–282. https://pubmed. ncbi.nlm.nih.gov/23092060/ (2012). *(Estatística kappa (concordância entre avaliadores da revisão).)*
- **[27]** Ryan R, Synnot A, Pictor M, et al. Cochrane Consumers and Communication Group Data extraction template for included studies., https://opal.latrobe.edu.au/articles/journal_contribution/ Data_extraction_template/6818852 (2016, accessed 9 March 2021). *(Modelo de extração de dados (metodologia da revisão).)*
- **[30]** Fuccio L, Minardi ME, Zagari RM, et al. Meta-analysis: duration of first-line proton-pump inhibitor based triple therapy for Helicobacter pylori eradication. Ann Intern Med 2007; 147: 553–562. https://pubmed.ncbi.nlm.nih.gov/17938394/ (2007). *(Metanálise médica, citada só pelo método.)*
- **[31]** Liberati A, Altman DG, Tetzlaff J, et al. The PRISMA statement for reporting systematic reviews and meta-analyses of studies that evaluate health care interventions: explanation and elaboration. J Clin Epidemiol 2009; 62: e1–34. *(PRISMA (metodologia de revisão).)*
- **[59]** World Health Organization. Expert Committee on Health Statistics: Eighth Report, 1963. *(Relatório da OMS de 1963.)*
- **[61]** Hevner A, Ram S, March ST, et al. Design science in information system research. MIS Q 2004; 28: 75–105. *(Design science (metodologia).)*
- **[62]** Palinkas LA, Horwitz SM, Green CA, et al. Purposeful sampling for qualitative data collection and analysis in mixed method implementation research. Adm Policy Ment Health 2015; 42: 533–544. *(Amostragem qualitativa (metodologia).)*
- **[63]** Ames H, Glenton C and Lewin S. Purposive sampling in a qualitative evidence synthesis: a worked example from a synthesis on parental perceptions of vaccination communication. BMC Med Res Methodol 2019; 19: 26. *(Amostragem qualitativa (metodologia).)*

## 2. Wichmann e Leyer (2021), JMIR: 72 referências

O artigo é um estudo de aceitação. A maioria das referências é de psicologia, aceitação de tecnologia e estatística, e as técnicas repetem a revisão de 2022.

### 2.1 Referências técnicas

- **[4]** Yoo S, Jung SY, Kim S, Kim E, Lee K, Chung E, et al. A personalized mobile patient guide system for a patient-centered smart hospital: Lessons learned from a usability test and satisfaction survey in a tertiary university hospital. Int J Med Inform 2016 Jul;91:20-30. [doi: 10.1016/j.ijmedinf.2016.04.003]
  - = revisão nº 43.
- **[5]** ⭐ *Emb*. Fazio M, Buzachis A, Galletta A, Celesti A, Villari M. A proximity-based indoor navigation system tackling the COVID-19 social distancing measures. Piscataway, NJ: IEEE; 2020 Oct 12 Presented at: 2020 IEEE Symposium on Computers and Communications (ISCC); 2020 07 07-10; Rennes, France p. 1-6. [doi: 10.1109/ISCC50000.2020.9219634]
  - Navegação interna por proximidade para o distanciamento social na COVID-19.
- **[6]** Wichmann J, Leyer M. Why do visitors intend to use Indoor Navigation and Indoor Localization Systems in Hospitals? A Quantitative Survey from Germany. In: Proceedings of the 54th Hawaii International Conference on System Sciences. Honolulu, HI. USA: University of Hawai’i at Manoa; 2021 Jan 05 Presented at: Hawaii International Conference on System Sciences 2021; 2021 01 04-08; Shidler College of Business, University of Hawaii at Manoa p. 3694-3703. [doi: 10.24251/HICSS.2021.447]
  - Estudo de aceitação dos mesmos autores (HICSS 2021).
- **[7]** ⭐⭐ *Ambos*. Van Haute T, De Poorter E, Crombez P, Lemic F, Handziski V, Wirström N, et al. Performance analysis of multiple Indoor Positioning Systems in a healthcare environment. Int J Health Geogr 2016 Feb 03;15:7 [FREE Full text] [doi: 10.1186/s12942-016-0034-z] (page number not for citation purposes)
  - = revisão nº 53 (van Haute et al. 2016), com a lista completa de autores.
- **[8]** ⭐ *Emb*. Konecny J, Prauzek M, Martinek R, Michalek L, Tomis M. Real-time Patient Localization in Urgent Care: System Design and Hardware Perspective. In: 2018 IEEE 20th International Conference on e-Health Networking, Applications and Services (Healthcom). Piscataway, NJ: IEEE; 2018 Nov 12 Presented at: International Conference on e-Health Networking, Applications and Services (Healthcom); 2018 09 17-20; Ostrava, Czech Republic p. 1-5. [doi: 10.1109/HealthCom.2018.8531110]
  - = revisão nº 17 (infravermelho).
- **[9]** ⭐ *ML*. Hsiao C, Sung Y, Lau S, Chen C, Hsiao F, Chu H, et al. Towards long-term mobility tracking in NTU hospital’s elder care center. In: IEEE International Conference on Pervasive Computing and Communications workshops (PerCom workshops). Piscataway, NJ: IEEE; 2011 May 12 Presented at: IEEE International Conference on Pervasive Computing and Communications workshops (PerCom workshops); 2011 03 21-25; Seattle, WA, USA p. 649-654. [doi: 10.1109/PERCOMW.2011.5766969]
  - = revisão nº 6.
- **[10]** Market Research Report: Indoor Positioning and Indoor Navigation (IPIN) Market 2020. Lanjudkar P. URL: https://www. alliedmarketresearch.com/indoor-positioning-and-indoor-navigation-ipin-market [accessed 2020-09-23]
  - Relatório de mercado; fonte comercial.
- **[11]** ⭐ *Emb*. Chen C, Hsieh C, Liao Y, Yin T. Implementation of Wearable Devices and Indoor Positioning System for a Smart Hospital Environment. Piscataway, NJ: IEEE; 2018 Nov 19 Presented at: 2018 International Symposium in Sensing and Instrumentation in IoT Era (ISSI); 2018 09 06-07; Shanghai, China p. 1-5. [doi: 10.1109/ISSI.2018.8538176]
  - Vestíveis e IPS num hospital inteligente (simpósio de sensores e IoT).
- **[12]** Success Story:Helions Klinikum Erfurt. insoft GmbH. URL: https://www.infsoft.com/de/branchen/gesundheit-pharma [accessed 2020-05-19]
  - Caso comercial (infsoft); fonte não acadêmica.
- **[13]** Technology. Sonitor IPS Holding AS. 2020. URL: https://www.sonitor.com/ultrasound-innovation [accessed 2020-05-19]
  - Página de produto (Sonitor, ultrassom); fonte não acadêmica.
- **[18]** Arning K, Ziefle M, Li M, Kobbelt L. Insights into user experiences and acceptance of mobile indoor navigation devices. In: Proceedings of the 11th International Conference on Mobile and Ubiquitous Multimedia. New York, NY: ACM; 2012 Dec 04 Presented at: International Conference on Mobile and Ubiquitous Multimedia; 2012 12 04-06; Ulm, Germany p. 1-10. [doi: 10.1145/2406367.2406417]
  - Aceitação de dispositivos de navegação interna.
- **[19]** ⭐ *Ambos*. Anagnostopoulos G, Deriaz M, Gaspoz J, Konstantas D, Guessous I. Navigational needs and requirements of hospital staff: Geneva University hospitals case study. In: 2017 International Conference on Indoor Positioning and Indoor Navigation (IPIN). Piscataway, NJ: IEEE; 2017 Nov 23 Presented at: International Conference on Indoor Positioning and Indoor Navigation (IPIN); 2017 09 18-21; Sapporo, Japan. [doi: 10.1109/IPIN.2017.8115958]
  - Necessidades e requisitos de navegação da equipe dos Hospitais Universitários de Genebra. Pode justificar que precisão é necessária.
- **[21]** ⭐ *ML*. Chriki A, Touati H, Snoussi H. SVM-based indoor localization in Wireless Sensor Networks. In: 2017 13th International Wireless Communications and Mobile Computing Conference (IWCMC). Piscataway, NJ: IEEE; 2017 Jul 20 Presented at: International Wireless Communications and Mobile Computing Conference (IWCMC); 2017 06 26-30; Valencia, Spain p. 1144-1149. [doi: 10.1109/IWCMC.2017.7986446]
  - = revisão nº 12 (SVM).
- **[26]** ⭐ *Ambos*. Farid Z, Nordin R, Ismail M. Recent Advances in Wireless Indoor Localization Techniques and System. Journal of Computer Networks and Communications 2013;2013:1-12. [doi: 10.1155/2013/185138]
  - = revisão nº 13.
- **[27]** ⭐ *Emb*. Karimpour N, Karaduman B, Ural A, Challenger M, Dagdeviren O. IoT based Hand Hygiene Compliance Monitoring. In: 2019 International Symposium on Networks, Computers and Communications (ISNCC). InInternational Symposium on Networks, Computers and Communications (ISNCC): IEEE; 2019 Nov 21 Presented at: International Symposium on Networks, Computers and Communications (ISNCC); 2019 06 18-20; Istanbul, Turkey. [doi: 10.1109/ISNCC.2019.8909151]
  - = revisão nº 14.
- **[28]** ⭐ *Emb*. van der Ham MFS, Zlatanova S, Verbree E, Voûte R. Real Time Localization of Assets in Hospitals Using Quuppa Indoor Positioning Technology. ISPRS Ann Photogramm Remote Sens Spatial Inf Sci 2016 Sep 05;IV-4/W1:105-110. [doi: 10.5194/isprs-annals-iv-4-w1-105-2016] (page number not for citation purposes)
  - = revisão nº 16.
- **[33]** ⭐ *Ambos*. Basiri A, Lohan ES, Moore T, Winstanley A, Peltola P, Hill C, et al. Indoor location based services challenges, requirements and usability of current solutions. Computer Science Review 2017 May;24:1-12. [doi: 10.1016/j.cosrev.2017.03.002]
  - Desafios, requisitos e usabilidade de serviços de localização interna. Útil na motivação.
- **[44]** ⭐⭐ *Ambos*. Zafari F, Gkelias A, Leung KK. A Survey of Indoor Localization Systems and Technologies. IEEE Commun Surv Tutorials 2019;21(3):2568-2599. [doi: 10.1109/COMST.2019.2911558]
  - = revisão nº 29, com os três autores corretos (Zafari, Gkelias e Leung).
- **[50]** Hair JF, Ringle CM, Sarstedt M. PLS-SEM: Indeed a Silver Bullet. The Journal of Marketing Theory and Practice 2011 Mar 15;19(2):139-152. [doi: 10.2753/MTP1069-6679190202]
  - PLS-SEM (método estatístico do próprio estudo). Não tem paralelo honesto com o ML do BluePoint.
- **[72]** ⭐ *Emb*. Townsend K. Getting started with Bluetooth low energy. Sebastopol, CA: O‘Reilly; 2014.
  - Livro introdutório de Bluetooth Low Energy (O'Reilly). Complementa a especificação do Bluetooth SIG nos conceitos de anúncio BLE.

### Aceitação de tecnologia, comportamento e psicologia (não servem)

- **[14]** Oldeweme A, Märtins J, Westmattelmann D, Schewe G. The Role of Transparency, Trust, and Social Influence on Uncertainty Reduction in Times of Pandemics: Empirical Study on the Adoption of COVID-19 Tracing Apps. J Med Internet Res 2021 Feb 08;23(2):e25893 [FREE Full text] [doi: 10.2196/25893]
- **[15]** von Wyl V, Höglinger M, Sieber C, Kaufmann M, Moser A, Serra-Burriel M, et al. Drivers of Acceptance of COVID-19 Proximity Tracing Apps in Switzerland: Panel Survey Analysis. JMIR Public Health Surveill 2021 Jan 06;7(1):e25701 [FREE Full text] [doi: 10.2196/25701]
- **[16]** Davis FD. Perceived Usefulness, Perceived Ease of Use, and User Acceptance of Information Technology. MIS Quarterly 1989 Sep;13(3):319. [doi: 10.2307/249008]
- **[17]** Dillon A, Morris M. User acceptance of new information technology - theories and models. Annual Review of Information Science and Technology 1996;31:3-32 [FREE Full text]
- **[20]** Fishbein M, Ajzen I. Predicting and changing behavior: The reasoned action approach. New York, NY: Hove: Psychology Press; 2010.
- **[29]** Elkhodr M, Mubin O, Iftikhar Z, Masood M, Alsinglawi B, Shahid S, et al. Technology, Privacy, and User Opinions of COVID-19 Mobile Apps for Contact Tracing: Systematic Search and Content Analysis. J Med Internet Res 2021 Feb 09;23(2):e23467. [doi: 10.2196/23467]
- **[30]** Altmann S, Milsom L, Zillessen H, Blasone R, Gerdon F, Bach R, et al. Acceptability of App-Based Contact Tracing for COVID-19: Cross-Country Survey Study. JMIR Mhealth Uhealth 2020 Aug 28;8(8):e19857 [FREE Full text] [doi: 10.2196/19857]
- **[31]** Zimmermann BM, Fiske A, Prainsack B, Hangel N, McLennan S, Buyx A. Early Perceptions of COVID-19 Contact Tracing Apps in German-Speaking Countries: Comparative Mixed Methods Study. J Med Internet Res 2021 Feb 08;23(2):e25525 [FREE Full text] [doi: 10.2196/25525]
- **[32]** Saw YE, Tan EY, Liu JS, Liu JC. Predicting Public Uptake of Digital Contact Tracing During the COVID-19 Pandemic: Results From a Nationwide Survey in Singapore. J Med Internet Res 2021 Feb 03;23(2):e24730 [FREE Full text] [doi: 10.2196/24730]
- **[34]** Venkatesh V, Davis FD. A Theoretical Extension of the Technology Acceptance Model: Four Longitudinal Field Studies. Management Science 2000 Feb;46(2):186-204. [doi: 10.1287/mnsc.46.2.186.11926]
- **[35]** Fishbein M, Ajzen I. Belief, attitude, intention and behavior: An introduction to theory and research. Reading, Mass. Reading, Mass: Addison-Wesley; 1975.
- **[36]** Fishbein M. Attitude and the prediction of behavior. In: Fishbein M, editor. Readings in attitude theory and measurement. New York: Wiley; 1967.
- **[37]** Ajzen I, Cote NG. Attitudes and the prediction of behavior. In: Prislin R, Crano WD, editors. Attitudes and attitude change. New York, London: Psychology Press; 2008.
- **[38]** Ajzen I, Fishbein M. Attitudinal and normative variables as predictors of specific behavior. Journal of Personality and Social Psychology 1973;27(1):41-57. [doi: 10.1037/h0034440]
- **[39]** Armitage CJ, Conner M. Efficacy of the Theory of Planned Behaviour: a meta-analytic review. Br J Soc Psychol 2001 Dec;40(Pt 4):471-499.
- **[40]** Sheppard BH, Hartwick J, Warshaw PR. The Theory of Reasoned Action: A Meta-Analysis of Past Research with Recommendations for Modifications and Future Research. J Consum Res 1988 Dec;15(3):325. [doi: 10.1086/209170]
- **[41]** Han SH, Kim KJ, Yun MH, Hong SW, Kim J. Identifying mobile phone design features critical to user satisfaction. Hum Factors Man 2004;14(1):15-29. [doi: 10.1002/hfm.10051]
- **[42]** Gaither CA, Bagozzi RP, Ascione FJ, Kirking DM. A reasoned action approach to physicians' utilization of drug information sources. Pharm Res 1996 Sep;13(9):1291-1298. [doi: 10.1023/a:1016049311673]
- **[43]** Hüttel S, Leuchten M, Leyer M. The Importance of Social Norm on Adopting Sustainable Digital Fertilisation Methods. Organization and Environment 2020 Jun 01:108602662092907. [doi: 10.1177/1086026620929074]
- **[45]** Schönberger M, Čirjevskis A. Successful IT/IS Projects in Healthcare: Evaluation of Critical Success Factors. JEHM 2017 Oct 06;2017:1-18. [doi: 10.5171/2017.956068]
- **[46]** Choi W, Rho MJ, Park J, Kim K, Kwon YD, Choi IY. Information system success model for customer relationship management system in health promotion centers. Healthc Inform Res 2013 Jun;19(2):110-120 [FREE Full text] [doi: 10.4258/hir.2013.19.2.110]
- **[48]** Yao X, Wu Y, Liu H, Zhao X, Bian Y, Qu W. Analysis of Psychological Influences on Navigation Use While Driving Based on Extended Theory of Planned Behavior. Transportation Research Record 2019 May 09;2673(9):480-490. [doi: 10.1177/0361198119845666]
- **[56]** Yi MY, Jackson JD, Park JS, Probst JC. Understanding information technology acceptance by individual professionals: Toward an integrative view. Information and Management 2006 Apr;43(3):350-363. [doi: 10.1016/j.im.2005.08.006]
- **[57]** Yi MY, Fiedler KD, Park JS. Understanding the Role of Individual Innovativeness in the Acceptance of IT-Based Innovations: Comparative Analyses of Models and Measures. Decision Sciences 2006 Aug;37(3):393-426. [doi: 10.1111/j.1540-5414.2006.00132.x]
- **[62]** Morris MG, Venkatesh V. Age Differences in Technology Adoption Decisions: Implications for a Changing Work Force. Personnel Psychology 2000 Jun;53(2):375-403. [doi: 10.1111/j.1744-6570.2000.tb00206.x]
- **[63]** Venkatesh, Morris, Ackerman. A Longitudinal Field Investigation of Gender Differences in Individual Technology Adoption Decision-Making Processes. Organ Behav Hum Decis Process 2000 Sep;83(1):33-60. [doi: 10.1006/obhd.2000.2896]
- **[69]** Hameed MA, Counsell S, Swift S. A meta-analysis of relationships between organizational characteristics and IT innovation adoption in organizations. Information & Management 2012 Jul;49(5):218-232. [doi: 10.1016/j.im.2012.05.002]
- **[70]** Boudon R. Beyond Rational Choice Theory. Annu Rev Sociol 2003 Aug;29(1):1-21. [doi: 10.1146/annurev.soc.29.010202.100213]
- **[71]** Kaspar K. Motivations for Social Distancing and App Use as Complementary Measures to Combat the COVID-19 Pandemic: Quantitative Survey Study. J Med Internet Res 2020 Aug 27;22(8):e21613 [FREE Full text] [doi: 10.2196/21613]

### Orientação espacial e wayfinding (não servem)

- **[47]** O'Neill MJ. Evaluation of a Conceptual Model of Architectural Legibility. Environment and Behavior 2016 Jul 26;23(3):259-284. [doi: 10.1177/0013916591233001]
- **[58]** Malinowski JC. Mental rotation and real-world wayfinding. Percept Mot Skills 2001 Feb;92(1):19-30. [doi: 10.2466/pms.2001.92.1.19]
- **[59]** Halpern D. Sex differences in cognitive abilities. 4. ed. New York, NJ: Psychology Press; 2012.
- **[60]** Zijlstra E, Hagedoorn M, Krijnen WP, van der Schans CP, Mobach MP. Route complexity and simulated physical ageing negatively influence wayfinding. Appl Ergon 2016 Sep;56:62-67. [doi: 10.1016/j.apergo.2016.03.009]
- **[61]** Kirasic K. Age differences in adults’ spatial abilities, learning environmental layout, and wayfinding behavior. Spatial Cognition and Computation 2000;2(2):117-134. [doi: 10.1023/A:1011445624332]
- **[64]** Lawton CA, Charleston SI, Zieles AS. Individual- and Gender-Related Differences in Indoor Wayfinding. Environment and Behavior 2016 Jul 26;28(2):204-219. [doi: 10.1177/0013916596282003]
- **[65]** Wang C, Chen Y, Zheng S, Liao H. Gender and Age Differences in Using Indoor Maps for Wayfinding in Real Environments. IJGI 2018 Dec 27;8(1):11. [doi: 10.3390/ijgi8010011]
- **[66]** Lawton CA. Strategies for Indoor Wayfinding: The Role of Orientation. Journal of Environmental Psychology 1996 Jun;16(2):137-145. [doi: 10.1006/jevp.1996.0011]
- **[67]** Maguire EA, Burgess N, O’Keefe J. Human spatial navigation: cognitive maps, sexual dimorphism, and neural substrates. Current Opinion in Neurobiology 1999 Apr;9(2):171-177. [doi: 10.1016/s0959-4388(99)80023-3]

### Higiene, COVID-19 e saúde (não servem)

- **[1]** Aiello AE, Larson EL. What is the evidence for a causal link between hygiene and infections? The Lancet Infectious Diseases 2002 Feb;2(2):103-110. [doi: 10.1016/s1473-3099(02)00184-6]
- **[2]** Cerulli Irelli E, Orlando B, Cocchi E, Morano A, Fattapposta F, Di Piero V, et al. The potential impact of enhanced hygienic measures during the COVID-19 outbreak on hospital-acquired infections: A pragmatic study in neurological units. J Neurol Sci 2020 Nov 15;418:117111 [FREE Full text] [doi: 10.1016/j.jns.2020.117111]
- **[3]** Härter M, Bremer D, Scherer M, von dem Knesebeck O, Koch-Gromus U. [Impact of COVID-19-pandemic on Clinical Care, Work Flows and Staff at a University Hospital: Results of an Interview-study at the UKE]. Gesundheitswesen 2020 Sep;82(8-09):676-681 [FREE Full text] [doi: 10.1055/a-1226-6828]

### Método estatístico (PLS-SEM e amostras) (não servem)

- **[49]** Goodman JK, Cryder CE, Cheema A. Data Collection in a Flat World: The Strengths and Weaknesses of Mechanical Turk Samples. J Behav Dec Making 2012 Apr 02;26(3):213-224. [doi: 10.1002/bdm.1753]
- **[51]** Hulland J. Use of partial least squares (PLS) in strategic management research: a review of four recent studies. Strat Mgmt J 1999 Feb;20(2):195-204. [doi: 10.1002/(sici)1097-0266(199902)20:2<195::aid-smj13>3.0.co;2-7]
- **[52]** Cenfetelli RT, Bassellier G. Interpretation of Formative Measurement in Information Systems Research. MIS Quarterly 2009;33(4):689. [doi: 10.2307/20650323]
- **[53]** Henseler J, Dijkstra TK, Sarstedt M, Ringle CM, Diamantopoulos A, Straub DW, et al. Common Beliefs and Reality About PLS. Organizational Research Methods 2014 Apr 10;17(2):182-209. [doi: 10.1177/1094428114526928]
- **[54]** Henseler J, Ringle C, Sinkovics R. The use of partial least squares path modeling in international marketing. In: New challenges to international marketing. Bingley, England: Emerald Group Publishing Limited; 2009. (page number not for citation purposes)
- **[55]** Kortmann S. The Mediating Role of Strategic Orientations on the Relationship between Ambidexterity-Oriented Decisions and Innovative Ambidexterity. J Prod Innov Manag 2014 Jan 24;32(5):666-684. [doi: 10.1111/jpim.12151]

### Ilustrações e ícones (não servem)

- **[22]** pch.vector. Patients and doctors meeting and waiting in clinic hall. hospital interior illustration with reception, person in wheelchair. for visiting doctor office, medical examination, consultation. freepik. URL: https://tinyurl.com/tcukhauz [accessed 2021-02-11]
- **[23]** pch.vector. Tiny people using mobile application with map outdoors. freepik. URL: https://www.freepik.com/free-vector/ tiny-people-using-mobile-application-with-map-outdoors_9650838.htm#page=1&query=navigation&position=2 [accessed 2021-02-11]
- **[24]** smalllikeart. Wristband. flaticon. URL: https://tinyurl.com/2nk29v44 [accessed 2021-02-11]
- **[25]** Maksim. Simple router vector icon. Adobe Stock. URL: https://as1.ftcdn.net/v2/jpg/02/41/94/44/ 500_F_241944442_1im7Vt4pftETwc82ZaAtJJmR37ZCAvZ1.jpg [accessed 2021-02-11]

### Outros (não servem)

- **[68]** Lee C, Shim JP. An exploratory study of radio frequency identification (RFID) adoption in the healthcare industry. European Journal of Information Systems 2017 Dec 19;16(6):712-724. [doi: 10.1057/palgrave.ejis.3000716]

