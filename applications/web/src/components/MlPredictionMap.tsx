"use client";

import styles from "./MlPanel.module.css";
import { isPredicted, sourceLabel, type MlPrediction } from "@/lib/mlApi";

// Sala da D1: origem no centro, grade de −2 a +2 m e beacons nos cantos do quadrado de ±2,5 m.
const HALF = 2.5;
const SIZE = 420;
const PAD = 34;
const scale = (SIZE - 2 * PAD) / (2 * HALF);
const px = (x: number) => PAD + (x + HALF) * scale;
const py = (y: number) => SIZE - PAD - (y + HALF) * scale;
const BEACONS = [
  [HALF, HALF],
  [HALF, -HALF],
  [-HALF, HALF],
  [-HALF, -HALF],
];
const TICKS = [-2, -1, 0, 1, 2];

const fmt = (v: number) => v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function MlPredictionMap({ rows }: { rows: MlPrediction[] }) {
  const points = rows.filter(isPredicted);
  return (
    <svg
      className={styles.map}
      viewBox={`0 0 ${SIZE} ${SIZE}`}
      role="img"
      aria-label={`Mapa da sala D1 com ${points.length} posições previstas, em metros`}
    >
      <rect x={px(-HALF)} y={py(HALF)} width={2 * HALF * scale} height={2 * HALF * scale} className={styles.room} />
      {TICKS.map((t) => (
        <g key={t}>
          <line x1={px(t)} x2={px(t)} y1={py(HALF)} y2={py(-HALF)} className={styles.gridLine} />
          <line x1={px(-HALF)} x2={px(HALF)} y1={py(t)} y2={py(t)} className={styles.gridLine} />
          <text x={px(t)} y={SIZE - 12} textAnchor="middle" className={styles.axis}>
            {t}
          </text>
          <text x={16} y={py(t) + 4} textAnchor="middle" className={styles.axis}>
            {t}
          </text>
        </g>
      ))}
      {BEACONS.map(([x, y]) => (
        <rect key={`${x},${y}`} x={px(x) - 6} y={py(y) - 6} width={12} height={12} className={styles.beacon}>
          <title>Beacon</title>
        </rect>
      ))}
      {points.map((row) => (
        <circle
          key={row.id}
          cx={px(Math.max(-HALF, Math.min(HALF, row.x_m)))}
          cy={py(Math.max(-HALF, Math.min(HALF, row.y_m)))}
          r={5}
          className={row.source === "synthetic" ? styles.pointSynthetic : styles.pointObserved}
        >
          <title>
            {`${row.recordingID} · janela ${row.window_index} · ${fmt(row.x_m)} / ${fmt(row.y_m)} m · ${row.n_beacons} beacons · ${sourceLabel(row.source)}`}
          </title>
        </circle>
      ))}
    </svg>
  );
}
