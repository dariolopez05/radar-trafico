import type { NextConfig } from "next";

const enDesarrollo = process.env.NODE_ENV === "development";

const config: NextConfig = {
  // Compilado son archivos sueltos que sirve Python: para usar el panel no hace falta Node.
  output: enDesarrollo ? undefined : "export",
  ...(enDesarrollo && {
    rewrites: async () => [
      { source: "/api/:ruta*", destination: "http://127.0.0.1:8000/api/:ruta*" },
    ],
  }),
};

export default config;
