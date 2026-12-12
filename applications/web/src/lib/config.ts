/** Runtime configuration, read from NEXT_PUBLIC_* env vars with safe defaults. */

export const config = {
  apiBaseUrl: process.env.NEXT_PUBLIC_API_BASE_URL ?? "https://tracker-app-ios-production.up.railway.app",
  // API de ML (applications/ml, serviço bluepoint-ml no Railway): previsões do modelo D1 para /ml.
  mlApiBaseUrl: process.env.NEXT_PUBLIC_ML_API_BASE_URL ?? "https://bluepoint-ml-production.up.railway.app",
  pollIntervalMs: Number(process.env.NEXT_PUBLIC_POLL_INTERVAL_MS ?? "1000"),
  // Real data by default: the map reads GET /fixes/stream. Set NEXT_PUBLIC_USE_MOCK=true only to
  // develop the UI without an API running.
  useMock: (process.env.NEXT_PUBLIC_USE_MOCK ?? "false") === "true",
} as const;
