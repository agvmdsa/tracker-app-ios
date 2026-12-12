import styles from "@/app/dashboard.module.css";
import { observerColor } from "@/lib/floor";
import type { Track } from "@/lib/tracks";

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** Idade aproximada, só na unidade mais relevante: "agora", "há 5 min", "há 3 h", "há 7 dias". */
function age(iso: string): string {
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 10) return "agora";
  if (s < 60) return "há menos de 1 min";
  const min = Math.floor(s / 60);
  if (min < 60) return `há ${min} min`;
  const h = Math.floor(min / 60);
  if (h < 24) return `há ${h} h`;
  const d = Math.floor(h / 24);
  if (d < 60) return `há ${plural(d, "dia", "dias")}`;
  return `há ${plural(Math.floor(d / 30), "mês", "meses")}`;
}

/** Idade exata, para o hover: "7 dias, 2 h, 15 min e 3 s". */
function exactAge(iso: string): string {
  let s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  const parts: string[] = [];
  for (const [size, one, many] of [
    [86400, "dia", "dias"],
    [3600, "h", "h"],
    [60, "min", "min"],
  ] as const) {
    const n = Math.floor(s / size);
    s -= n * size;
    if (n > 0) parts.push(plural(n, one, many));
  }
  parts.push(`${s} s`);
  return parts.length > 1 ? `${parts.slice(0, -1).join(", ")} e ${parts[parts.length - 1]}` : parts[0];
}

function lastCapture(iso: string): string {
  const when = new Date(iso).toLocaleString("pt-BR", { dateStyle: "full", timeStyle: "medium" });
  return `Última captura: ${when} (${exactAge(iso)} atrás)`;
}

export function ObserverLegend({
  tracks,
  emptyText = "Nenhum observador reportando posição no momento.",
}: {
  tracks: Track[];
  emptyText?: string;
}) {
  if (tracks.length === 0) {
    return <div className={styles.empty}>{emptyText}</div>;
  }
  return (
    <ul className={styles.legend}>
      {tracks.map((t) => (
        <li key={t.observerID} className={styles.legendItem}>
          <span
            className={styles.swatch}
            style={{ background: observerColor(t.observerID) }}
          />
          <div className={styles.legendBody}>
            <span className={styles.mono}>{t.observerID}</span>
            <span className={styles.legendMeta}>
              ({t.current.x.toFixed(2)}, {t.current.y.toFixed(2)}) m · ±
              {t.current.uncertaintyMeters.toFixed(2)} ·{" "}
              <span className={styles.age} tabIndex={0} title={lastCapture(t.current.recordedAt)}>
                {age(t.current.recordedAt)}
              </span>
            </span>
          </div>
        </li>
      ))}
    </ul>
  );
}
