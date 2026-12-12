"use client";

import { useCallback, useMemo, useState } from "react";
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
import { toTracks } from "@/lib/tracks";

export default function DashboardPage() {
  const health = usePolling(useCallback(() => api.health(), []), config.pollIntervalMs);
  // Event-driven, not polled: subscribes once to GET /fixes/stream (Server-Sent Events) and gets
  // pushed each new fix as the backend receives it, instead of re-fetching on a timer.
  const fixes = useFixStream();
  const [showHeatmap, setShowHeatmap] = useState(true);

  const tracks = useMemo(() => toTracks(fixes.data ?? []), [fixes.data]);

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
            <h1 className={styles.title}>Mapa ao vivo</h1>
            <p className={styles.subtitle}>
              Posições recebidas em <span className={styles.mono}>/fixes/stream</span> (Server-Sent
              Events) de <span className={styles.mono}>{config.apiBaseUrl}</span>
            </p>
          </div>
          <div className={styles.meta}>
            <HealthBadge status={healthStatus} />
            <span className={styles.statusRow}>
              <span
                className={`${styles.dot} ${streamStatus === "ok" ? styles.dotOk : streamStatus === "down" ? styles.dotBad : styles.dotWarn}`}
              />
              {streamStatus === "ok" ? "Ao vivo" : streamStatus === "down" ? "Reconectando…" : "Conectando…"}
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

        <section className={styles.mapLayout}>
          <div className={styles.card}>
            <div className={styles.cardHead}>
              <h2 className={styles.panelTitle}>Planta da sala · 10 × 5 m</h2>
              <label className={styles.checkboxRow}>
                <input
                  type="checkbox"
                  checked={showHeatmap}
                  onChange={(e) => setShowHeatmap(e.target.checked)}
                />
                Mapa de calor
              </label>
            </div>
            <FloorMap tracks={tracks} fixes={fixes.data ?? []} showHeatmap={showHeatmap} />
          </div>

          <div className={styles.side}>
            <section className={styles.statStack}>
              <StatCard label="Observadores" value={tracks.length} />
              <StatCard
                label="Posições"
                value={fixes.data?.length ?? "—"}
                hint="na janela atual"
              />
            </section>
            <div className={styles.card}>
              <div className={styles.cardHead}>
                <h2 className={styles.panelTitle}>Observadores</h2>
              </div>
              <ObserverLegend tracks={tracks} />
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
