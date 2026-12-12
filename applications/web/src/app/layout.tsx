import type { Metadata } from "next";
import { Archivo_Black, Gasoek_One, Inter, Poppins } from "next/font/google";
import "./globals.css";

// As mesmas quatro famílias do site do grupo (Google Sites). O next/font baixa os arquivos no build
// e os serve do próprio domínio, sem pedir nada ao Google quando a página abre.
const display = Archivo_Black({ subsets: ["latin"], weight: "400", variable: "--font-display", display: "swap" });
const wordmark = Gasoek_One({ subsets: ["latin"], weight: "400", variable: "--font-wordmark", display: "swap" });
const text = Inter({ subsets: ["latin"], weight: ["400", "600", "800"], variable: "--font-text", display: "swap" });
const pop = Poppins({ subsets: ["latin"], weight: ["600", "700"], variable: "--font-pop", display: "swap" });

export const metadata: Metadata = {
  title: { default: "BluePoint — Mapa ao vivo", template: "BluePoint — %s" },
  description: "Mapa ao vivo das posições do BluePoint, localização indoor com beacons BLE",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="pt-BR" className={`${display.variable} ${wordmark.variable} ${text.variable} ${pop.variable}`}>
      <body>{children}</body>
    </html>
  );
}
