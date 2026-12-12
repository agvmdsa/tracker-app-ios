/**
 * Cliente da API de ML (applications/ml/ml_demo/api.py), o serviço bluepoint-ml no Railway.
 * Só leitura: GET /ml/health, /ml/metrics e /ml/predictions, todas sem chave de API.
 */

import { config } from "./config";

export interface MlHealth {
  status: string;
  model_id: string;
}

export interface MlMetrics {
  events: number;
  windows: number;
  predicted: number;
  dead_letters: number;
  events_by_recording: Record<string, number>;
}

export interface MlPrediction {
  id: number;
  recordingID: string;
  window_index: number;
  n_beacons: number;
  status: string;
  x_m: number | null;
  y_m: number | null;
  source: string;
}

async function get<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${config.mlApiBaseUrl}${path}`, { cache: "no-store" });
  } catch (cause) {
    throw new Error(`Sem conexão com a API de ML (${path}): ${String(cause)}`);
  }
  if (!res.ok) throw new Error(`A API de ML respondeu ${res.status} em ${path}`);
  return (await res.json()) as T;
}

export const mlApi = {
  health: () => get<MlHealth>("/ml/health"),
  metrics: () => get<MlMetrics>("/ml/metrics"),
  predictions: (recordingID?: string) => {
    const query = new URLSearchParams({ limit: "1000" });
    if (recordingID) query.set("recordingID", recordingID);
    return get<MlPrediction[]>(`/ml/predictions?${query}`);
  },
};

/** Gravações D2 (sala de 10 × 5 m, outra origem) não entram no mapa da sala D1. */
export const isD2Recording = (id: string) => id.startsWith("d2-");

export const isPredicted = (row: MlPrediction): row is MlPrediction & { x_m: number; y_m: number } =>
  row.status === "predicted" && Number.isFinite(row.x_m) && Number.isFinite(row.y_m);

export const sourceLabel = (source: string) =>
  ({ synthetic: "Sintética", derived_fixture: "Amostra derivada", local_replay: "Replay local" })[source] ?? source;
