import "@fontsource-variable/ibm-plex-sans";
import "./globals.css";
import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Radar de tráfico",
  description: "Vehículos contados y velocidad estimada a partir de un vídeo",
};

export default function Estructura({ children }: { children: ReactNode }) {
  return (
    <html lang="es">
      <body>{children}</body>
    </html>
  );
}
