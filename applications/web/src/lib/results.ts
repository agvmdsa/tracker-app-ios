// Resultados offline dos modelos, copiados das saídas versionadas dos notebooks
// (notebooks/ml/treino-d1.ipynb e notebooks/ml/filtros-temporais-d2.ipynb).

export interface Metric {
  label: string;
  /** Rótulo curto, para o cabeçalho da tabela. */
  short: string;
  unit: "m" | "%";
}

export interface ResultRow {
  method: string;
  values: number[];
}

export interface ResultGroup {
  label?: string;
  rows: ResultRow[];
}

export interface ResultSet {
  id: string;
  tab: string;
  title: string;
  description: string;
  metrics: Metric[];
  defaultMetric: number;
  groups: ResultGroup[];
  note?: string;
  notebook: { label: string; href: string };
}

const REPO = "https://github.com/agvmdsa/tracker-app-ios/blob/master/notebooks/ml";

export const RESULT_SETS: ResultSet[] = [
  {
    id: "d1",
    tab: "Avaliação D1",
    title: "Avaliação histórica D1",
    description:
      "Teste retrospectivo em outro dia (26/11), com posições fixas na mesma sala e no mesmo iPhone: " +
      "551 janelas de 3 s, modelos treinados nas gravações de 25/11.",
    metrics: [
      { label: "Erro médio (m)", short: "Média (m)", unit: "m" },
      { label: "Mediana (m)", short: "Mediana (m)", unit: "m" },
      { label: "P90 (m)", short: "P90 (m)", unit: "m" },
      { label: "Até 1 m (%)", short: "Até 1 m (%)", unit: "%" },
    ],
    defaultMetric: 0,
    groups: [
      {
        rows: [
          { method: "Centro do treino", values: [1.906, 2.005, 2.831, 11.8] },
          { method: "k-NN", values: [1.616, 1.505, 2.789, 30.1] },
          { method: "CART", values: [1.62, 1.543, 2.479, 22.5] },
          { method: "Random Forest", values: [1.566, 1.499, 2.584, 29.2] },
          { method: "Ridge", values: [1.66, 1.702, 2.46, 18.0] },
        ],
      },
    ],
    notebook: { label: "Ver notebook de treinamento", href: `${REPO}/treino-d1.ipynb` },
  },
  {
    id: "d2-filtros",
    tab: "Filtragem temporal D2",
    title: "Filtragem temporal na D2",
    description:
      "Pixel 6a, 50 posições numa área de 10 × 5 m. Holdout: 10 posições fora do treino e da seleção " +
      "(200 janelas). LOPO: cada uma das 50 posições prevista por modelos que não a viram (1.000 janelas). " +
      "Os métodos por janela olham 3 s por vez; os demais usam as atualizações anteriores da gravação.",
    metrics: [
      { label: "Erro médio no holdout (m)", short: "Holdout (m)", unit: "m" },
      { label: "Erro médio no LOPO (m)", short: "LOPO (m)", unit: "m" },
      { label: "LOPO até 2 m (%)", short: "LOPO ≤ 2 m (%)", unit: "%" },
    ],
    defaultMetric: 1,
    groups: [
      {
        label: "Por janela",
        rows: [
          { method: "Random Forest (por janela)", values: [2.567, 2.33, 42.0] },
          { method: "Aplicativo sem limite de velocidade", values: [2.544, 2.572, 39.9] },
          { method: "Sem memória, log-distância do aplicativo", values: [2.45, 2.28, 44.8] },
          { method: "Sem memória, log-distância + kernel ridge", values: [2.414, 2.206, 49.4] },
        ],
      },
      {
        label: "Limite de velocidade",
        rows: [
          { method: "Random Forest + limite de velocidade", values: [2.432, 2.174, 44.7] },
          { method: "Aplicativo (limite de 1,5 km/h)", values: [2.1, 2.07, 52.9] },
          { method: "Aplicativo + Random Forest no resíduo", values: [2.098, 1.874, 59.9] },
        ],
      },
      {
        label: "Filtro de partículas",
        rows: [
          { method: "PF-LD (log-distância do aplicativo)", values: [1.629, 1.567, 67.6] },
          { method: "PF-LDfit (log-distância por beacon)", values: [1.616, 1.431, 78.6] },
          { method: "PF-KR (estilo Murata)", values: [1.505, 1.401, 79.5] },
        ],
      },
    ],
    note:
      "As gravações são paradas: o filtro de partículas ganha por acumular evidência sobre uma posição " +
      "que não muda. Num teste de salto semissintético, ele ainda erra de 0,4 a 1,6 m a mais 20 s depois " +
      "da mudança de posição, enquanto o aplicativo se recupera em 5 a 20 s.",
    notebook: { label: "Ver notebook de filtragem temporal", href: `${REPO}/filtros-temporais-d2.ipynb` },
  },
];
