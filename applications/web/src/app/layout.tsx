import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "BluePoint — Mapa ao vivo",
  description: "Mapa ao vivo das posições do BluePoint",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
