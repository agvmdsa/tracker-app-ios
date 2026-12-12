"use client";

import { useCallback, useMemo, useState } from "react";
import styles from "../dashboard.module.css";
import panel from "@/components/MlPanel.module.css";
import { HealthBadge } from "@/components/HealthBadge";
import { MlPredictionMap } from "@/components/MlPredictionMap";
import { ModelResults } from "@/components/ModelResults";
import { SiteNav } from "@/components/SiteNav";
import { StatCard } from "@/components/StatCard";
import { usePolling } from "@/hooks/usePolling";
import { config } from "@/lib/config";
import { isD2Recording, isPredicted, mlApi, sourceLabel } from "@/lib/mlApi";

const POLL_MS = 5000;
const number = (v: number) => v.toLocaleString("pt-BR");
const coord = (v: number) => v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export default function MlPage() {
  const [recording, setRecording] = useState("");
  const health = usePolling(useCallback(() => mlApi.health(), []), POLL_MS);
  const metrics = usePolling(useCallback(() => mlApi.metrics(), []), POLL_MS);
  const predictions = usePolling(
    useCallback(() => mlApi.predictions(recording || undefined), [recording]),
    POLL_MS,
  );

  const recordings = useMemo(
    () => Object.keys(metrics.data?.events_by_recording ?? {}).filter((id) => !isD2Recording(id)).sort(),
    [metrics.data],
  );
  const rows = useMemo(
    () => (predictions.data ?? []).filter((row) => !isD2Recording(row.recordingID)),
    [predictions.data],
  );
  const m = metrics.data;
  const events = m ? recordings.reduce((total, id) => total + (m.events_by_recording[id] ?? 0), 0) : null;
  const error = health.error ?? metrics.error ?? predictions.error;
  const healthStatus = health.error ? "down" : health.data?.status === "ready" ? "ok" : "unknown";

  return (
    <div className={styles.page}>
      <header className={styles.masthead}>
        <div className={styles.mastheadInner}>
          <div>
            <div className={styles.brandRow}>
              <span className={styles.wordmark}>BluePoint</span>
              <span className={styles.badge}>CESAR School · GP16</span>
            </div>
            <SiteNav />
            <h1 className={styles.title}>Painel de ML</h1>
            <p className={styles.subtitle}>
              Previsões do modelo da D1 recebidas de{" "}
              <span className={styles.mono}>{config.mlApiBaseUrl}</span> e resultados offline das bases D1 e D2.
            </p>
          </div>
          <div className={styles.meta}>
            <HealthBadge status={healthStatus} />
            <span className={styles.updated}>
              Atualizado {metrics.lastUpdated ? metrics.lastUpdated.toLocaleTimeString("pt-BR") : "—"}
            </span>
            <button
              className={styles.button}
              onClick={() => {
                health.refresh();
                metrics.refresh();
                predictions.refresh();
              }}
            >
              Atualizar
            </button>
          </div>
        </div>
      </header>

      <main className={styles.content}>
        {error ? (
          <div className={styles.errorBanner}>
            Sem conexão com a API de ML. Os dados exibidos podem estar desatualizados.
          </div>
        ) : null}

        <section className={panel.statGrid} aria-label="Indicadores da operação">
          <StatCard label="Eventos recebidos" value={events === null ? "—" : number(events)} />
          <StatCard label="Janelas com previsão" value={m ? number(m.predicted) : "—"} />
          <StatCard label="Janelas sem previsão" value={m ? number(m.windows - m.predicted) : "—"} />
          <StatCard label="Mensagens rejeitadas" value={m ? number(m.dead_letters) : "—"} />
        </section>

        <section className={panel.layout}>
          <div className={styles.card}>
            <div className={styles.cardHead}>
              <h2 className={styles.panelTitle}>Posições previstas · sala D1 (5 × 5 m)</h2>
              <label className={panel.select}>
                Gravação
                <select value={recording} onChange={(e) => setRecording(e.target.value)}>
                  <option value="">Todas</option>
                  {recordings.map((id) => (
                    <option key={id} value={id}>
                      {id}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <MlPredictionMap rows={rows} />
            <p className={panel.legend}>
              <span>
                <i className={`${panel.dot} ${panel.dotSynthetic}`} /> Sintética
              </span>
              <span>
                <i className={`${panel.dot} ${panel.dotObserved}`} /> Observada
              </span>
              <span>
                <i className={panel.square} /> Beacon
              </span>
              <span>Cada ponto é uma janela de 3 s; passe o mouse para ver os detalhes.</span>
            </p>
          </div>

          <div className={styles.card}>
            <div className={styles.cardHead}>
              <h2 className={styles.panelTitle}>Janelas recentes</h2>
            </div>
            <p className={panel.summary}>
              {rows.length ? `${number(rows.length)} janelas · até 1.000 por consulta` : "Nenhuma janela para esta seleção."}
            </p>
            <div className={panel.tableWrap}>
              <table className={panel.table}>
                <thead>
                  <tr>
                    <th scope="col">Gravação</th>
                    <th scope="col">Janela</th>
                    <th scope="col">Beacons</th>
                    <th scope="col">x / y (m)</th>
                    <th scope="col">Origem</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.id}>
                      <td>{row.recordingID}</td>
                      <td className={panel.num}>{row.window_index}</td>
                      <td className={panel.num}>{row.n_beacons}</td>
                      <td className={panel.num}>{isPredicted(row) ? `${coord(row.x_m)} / ${coord(row.y_m)}` : "Sem previsão"}</td>
                      <td>{sourceLabel(row.source)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
        {health.data ? <p className={panel.model}>Modelo em operação: {health.data.model_id}</p> : null}

        <ModelResults />
      </main>

      <footer className={styles.footer}>
        <div className={styles.footerInner}>
          <span className={styles.footerBrand}>BluePoint</span>
          <span>Localização indoor com beacons BLE · CESAR School · Aprendizado de Máquina · GP16</span>
        </div>
      </footer>
    </div>
  );
}
