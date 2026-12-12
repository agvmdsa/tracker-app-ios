import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Painel de ML",
  description: "Previsões do modelo de localização do BluePoint e resultados das bases D1 e D2",
};

export default function MlLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
