import type { Fix } from "./types";

/** Uma posição conta como "ao vivo" se o servidor a recebeu há no máximo este tempo. */
export const LIVE_WINDOW_MS = 2 * 60_000;

export type MapMode = "live" | "history";

/** Períodos do modo Histórico; `null` = tudo o que a API devolveu. */
export const HISTORY_PERIODS = [
  { id: "1h", label: "Última hora", ms: 60 * 60_000 },
  { id: "24h", label: "Últimas 24 h", ms: 24 * 60 * 60_000 },
  { id: "7d", label: "Últimos 7 dias", ms: 7 * 24 * 60 * 60_000 },
  { id: "all", label: "Tudo", ms: null },
] as const;

export type HistoryPeriod = (typeof HISTORY_PERIODS)[number]["id"];

/** Usa a hora de recebimento no servidor: o relógio do celular (recordedAt) pode estar adiantado. */
const receivedMs = (f: Fix) => new Date(f.receivedAt).getTime();

/** Só as posições recebidas nos últimos `windowMs` antes de `now`. */
export function fixesWithin(fixes: Fix[], now: number, windowMs: number | null): Fix[] {
  if (windowMs === null) return fixes;
  return fixes.filter((f) => now - receivedMs(f) <= windowMs);
}
