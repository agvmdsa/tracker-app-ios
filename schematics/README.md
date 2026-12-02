Diagramas do projeto, exigidos pela disciplina de Sistemas Embarcados.

- [`arquitetura/arquitetura.jpg`](arquitetura/arquitetura.jpg) — os nós e as ligações do sistema:
  *beacons* ESP32 (BLE) → coletor ESP32 e celular (iPhone/Android) → MQTT em IPv6/IPv4 para o
  Mosquitto (local, *docker compose*) e HTTPS para a API FastAPI → PostgreSQL, Grafana e mapa ao
  vivo (Next.js), todos no Railway.
