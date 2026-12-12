"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import styles from "./dashboard.module.css";
import { FloorMap } from "@/components/FloorMap";
import { HealthBadge } from "@/components/HealthBadge";
import { ObserverLegend } from "@/components/ObserverLegend";
import { SiteNav } from "@/components/SiteNav";
import { StatCard } from "@/components/StatCard";
import { useFixStream } from "@/hooks/useFixStream";
import { usePolling } from "@/hooks/usePolling";
import { api } from "@/lib/api";
import { config } from "@/lib/config";
import {
  HISTORY_PERIODS,
  LIVE_WINDOW_MS,
  fixesWithin,
  type HistoryPeriod,
  type MapMode,
} from "@/lib/fixWindow";
import { toTracks } from "@/lib/tracks";

export default function DashboardPage() {
  const health = usePolling(useCallback(() => api.health(), []), config.pollIntervalMs);
  // Event-driven, not polled: subscribes once to GET /fixes/stream (Server-Sent Events) and gets
  // pushed each new fix as the backend receives it, instead of re-fetching on a timer.
  const fixes = useFixStream();
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [mode, setMode] = useState<MapMode>("live");
  const [period, setPeriod] = useState<HistoryPeriod>("all");

  // Relógio da página: sem posições novas, as antigas saem do modo Ao vivo sozinhas.
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 5_000);
    return () => clearInterval(id);
  }, []);

  const windowMs =
    mode === "live" ? LIVE_WINDOW_MS : HISTORY_PERIODS.find((p) => p.id === period)!.ms;
  const shown = useMemo(
    () => fixesWithin(fixes.data ?? [], now, windowMs),
    [fixes.data, now, windowMs],
  );
  const tracks = useMemo(() => toTracks(shown), [shown]);
  const allCount = fixes.data?.length ?? 0;
  const liveMinutes = LIVE_WINDOW_MS / 60_000;

  const healthStatus = health.error
    ? "down"
    : health.data?.status === "ok"
      ? "ok"
      : "unknown";
  const streamStatus = fixes.error ? "down" : fixes.connected ? "ok" : "unknown";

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
            <h1 className={styles.title}>{mode === "live" ? "Mapa ao vivo" : "Histórico de posições"}</h1>
            <p className={styles.subtitle}>
              {mode === "live" ? (
                <>
                  Posições recebidas nos últimos {liveMinutes} min em{" "}
                  <span className={styles.mono}>/fixes/stream</span> (Server-Sent Events) de{" "}
                  <span className={styles.mono}>{config.apiBaseUrl}</span>
                </>
              ) : (
                <>
                  Últimas posições guardadas na API (
                  <span className={styles.mono}>{config.apiBaseUrl}</span>), filtradas por período
                </>
              )}
            </p>
          </div>
          <div className={styles.meta}>
            <HealthBadge status={healthStatus} />
            <span className={styles.statusRow}>
              <span
                className={`${styles.dot} ${streamStatus === "ok" ? styles.dotOk : streamStatus === "down" ? styles.dotBad : styles.dotWarn}`}
              />
              {streamStatus === "ok" ? "Conectado" : streamStatus === "down" ? "Reconectando…" : "Conectando…"}
            </span>
            <span className={styles.updated}>
              Atualizado {fixes.lastUpdated ? fixes.lastUpdated.toLocaleTimeString("pt-BR") : "—"}
            </span>
            <button className={styles.button} onClick={() => health.refresh()}>
              Verificar API
            </button>
          </div>
        </div>
      </header>

      <main className={styles.content}>
        {config.useMock ? (
          <div className={styles.banner}>
            <strong>Modo simulado.</strong> Os pontos abaixo são trajetos simulados, não dados reais.
            Defina <span className={styles.mono}>NEXT_PUBLIC_USE_MOCK=false</span> (o docker-compose já
            faz isso) para ler as posições reais de{" "}
            <span className={styles.mono}>{config.apiBaseUrl}</span>.
          </div>
        ) : null}

        {fixes.error ? <div className={styles.errorBanner}>{fixes.error.message}</div> : null}

        {mode === "live" && fixes.data && shown.length === 0 && allCount > 0 ? (
          <div className={styles.banner}>
            <strong>Ninguém na sala agora.</strong> Nenhum celular enviou posição nos últimos{" "}
            {liveMinutes} min; o mapa se atualiza sozinho quando alguém abrir o app. Para ver as
            coletas anteriores, use{" "}
            <button className={styles.linkButton} onClick={() => setMode("history")}>
              Histórico
            </button>
            .
          </div>
        ) : null}

        <section className={styles.mapLayout}>
          <div className={styles.card}>
            <div className={styles.cardHead}>
              <h2 className={styles.panelTitle}>Planta da sala · 10 × 5 m</h2>
              <div className={styles.segmented} role="group" aria-label="O que mostrar no mapa">
                <button
                  className={styles.segment}
                  aria-pressed={mode === "live"}
                  onClick={() => setMode("live")}
                >
                  Ao vivo
                </button>
                <button
                  className={styles.segment}
                  aria-pressed={mode === "history"}
                  onClick={() => setMode("history")}
                >
                  Histórico
                </button>
              </div>
              {mode === "history" ? (
                <label className={styles.periodSelect}>
                  Período
                  <select value={period} onChange={(e) => setPeriod(e.target.value as HistoryPeriod)}>
                    {HISTORY_PERIODS.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.label}
                      </option>
                    ))}
                  </select>
                </label>
              ) : null}
              <label className={styles.checkboxRow}>
                <input
                  type="checkbox"
                  checked={showHeatmap}
                  onChange={(e) => setShowHeatmap(e.target.checked)}
                />
                Mapa de calor
              </label>
            </div>
            <FloorMap tracks={tracks} fixes={shown} showHeatmap={showHeatmap} />
          </div>

          <div className={styles.side}>
            <section className={styles.statStack}>
              <StatCard label="Observadores" value={tracks.length} />
              <StatCard
                label="Posições"
                value={fixes.data ? shown.length : "—"}
                hint={
                  mode === "live"
                    ? `nos últimos ${liveMinutes} min`
                    : HISTORY_PERIODS.find((p) => p.id === period)!.label.toLowerCase()
                }
              />
            </section>
            <div className={styles.card}>
              <div className={styles.cardHead}>
                <h2 className={styles.panelTitle}>Observadores</h2>
              </div>
              <ObserverLegend
                tracks={tracks}
                emptyText={
                  mode === "live"
                    ? "Nenhum celular enviando posição agora."
                    : "Nenhuma posição neste período."
                }
              />
            </div>
          </div>
        </section>
      </main>

      <footer className={styles.footer}>
        <div className={styles.footerInner}>
          <span className={styles.footerBrand}>BluePoint</span>
          <span>Localização indoor com beacons BLE · CESAR School · Sistemas Embarcados · GP16</span>
        </div>
      </footer>
    </div>
  );
}
