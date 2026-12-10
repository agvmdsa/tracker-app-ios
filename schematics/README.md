Diagramas do projeto, exigidos pela disciplina de Sistemas Embarcados.

- [`arquitetura/arquitetura.jpg`](arquitetura/arquitetura.jpg) — os nós e as ligações do sistema:
  *beacons* ESP32 (BLE) → coletor ESP32 e celular (iPhone/Android). O coletor publica por MQTT
  (IPv6/IPv4) no Mosquitto local (*docker compose*), que uma API local assina e grava no PostgreSQL
  local. O coletor e o celular também enviam por HTTPS à API FastAPI, que roda no Railway com o
  PostgreSQL, o Grafana e o mapa ao vivo (Next.js). A figura é gerada a partir de
  [`arquitetura/arquitetura.svg`](arquitetura/arquitetura.svg) (edite o SVG e exporte de novo o JPG).
