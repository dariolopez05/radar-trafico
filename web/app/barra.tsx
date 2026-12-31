"use client";

import { ScanLineIcon } from "lucide-react";
import type { MouseEvent, ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { archivo, nombreLugar, type Analisis, type Camara } from "./datos";
import { Desplegable } from "./desplegable";

export type Destino = { vista: "videos"; id: number } | { vista: "directo"; id: string };

type Datos = {
  analisis: Analisis[];
  camaras: Camara[];
  actual: Destino | null;
  // La cámara que se está analizando ahora, se esté mirando o no.
  enMarcha: string | null;
  ocupado: boolean;
  alIr: (destino: Destino) => void;
  alAnalizar: () => void;
};

export const direccion = (d: Destino) =>
  d.vista === "videos" ? `?analisis=${d.id}` : `?directo=${d.id}`;

const mismo = (a: Destino | null, b: Destino) => a?.vista === b.vista && a.id === b.id;

const fecha = (a: Analisis) =>
  new Date(a.fecha).toLocaleDateString("es-ES", { day: "numeric", month: "short", year: "numeric" });

/** Lista de cámaras y análisis. En pantallas estrechas se reduce a un desplegable. */
export function Barra(datos: Datos) {
  const { analisis, camaras, actual, enMarcha, ocupado, alIr, alAnalizar } = datos;
  return (
    <>
      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col border-r bg-sidebar lg:flex">
        <p className="px-5 pt-5 pb-4 text-base font-semibold">Radar de tráfico</p>
        <nav aria-label="Cámaras y análisis" className="flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto px-3 pb-4">
          <Grupo titulo="Cámaras en directo">
            {camaras.map((c) => (
              <Enlace key={c.id} destino={{ vista: "directo", id: c.id }} actual={actual} alIr={alIr}>
                <span className="flex items-center justify-between gap-2">
                  <span className="truncate">{c.nombre}</span>
                  {enMarcha === c.id && (
                    <span className="flex shrink-0 items-center gap-1.5 text-xs text-destructive">
                      <span className="size-1.5 rounded-full bg-destructive" />
                      Activa
                    </span>
                  )}
                </span>
              </Enlace>
            ))}
          </Grupo>
          <Grupo titulo="Vídeos analizados">
            {analisis.map((a) => (
              <Enlace key={a.id} destino={{ vista: "videos", id: a.id }} actual={actual} alIr={alIr}>
                <span className="block truncate">{nombreLugar(a, camaras)}</span>
                <span className="block truncate text-xs font-normal text-muted-foreground">
                  {a.cruces} {a.cruces === 1 ? "cruce" : "cruces"}, {fecha(a)}
                </span>
              </Enlace>
            ))}
            {analisis.length === 0 && (
              <li className="px-2.5 py-1.5 text-muted-foreground">Todavía ninguno</li>
            )}
          </Grupo>
        </nav>
        <div className="flex flex-col gap-3 border-t p-4">
          <Button variant="outline" disabled={ocupado} onClick={alAnalizar}>
            <ScanLineIcon data-icon="inline-start" />
            Analizar vídeo
          </Button>
          <p className="text-xs text-muted-foreground">
            Todo se procesa en este ordenador. Las velocidades son estimadas.
          </p>
        </div>
      </aside>

      <header className="flex flex-wrap items-center gap-2 border-b bg-sidebar px-4 py-3 lg:hidden">
        <p className="mr-auto text-base font-semibold">Radar de tráfico</p>
        <Button variant="outline" disabled={ocupado} onClick={alAnalizar}>
          <ScanLineIcon data-icon="inline-start" />
          Analizar vídeo
        </Button>
        <Desplegable
          nombre="Cámara o análisis"
          className="w-full"
          valor={actual ? direccion(actual) : ""}
          alCambiar={(v) => {
            const destino = [
              ...camaras.map((c): Destino => ({ vista: "directo", id: c.id })),
              ...analisis.map((a): Destino => ({ vista: "videos", id: a.id })),
            ].find((d) => direccion(d) === v);
            if (destino) alIr(destino);
          }}
          opciones={[
            ...camaras.map((c) => ({
              valor: direccion({ vista: "directo", id: c.id }),
              texto: `En directo: ${c.nombre}`,
            })),
            ...analisis.map((a) => ({
              valor: direccion({ vista: "videos", id: a.id }),
              texto: `Vídeo ${a.id}: ${nombreLugar(a, camaras)}, ${archivo(a.video)}`,
            })),
          ]}
        />
      </header>
    </>
  );
}

function Grupo({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <div>
      <p className="px-2.5 pb-1.5 text-xs text-muted-foreground">{titulo}</p>
      <ul className="flex flex-col gap-0.5 text-sm">{children}</ul>
    </div>
  );
}

function Enlace({
  destino,
  actual,
  alIr,
  children,
}: {
  destino: Destino;
  actual: Destino | null;
  alIr: (destino: Destino) => void;
  children: ReactNode;
}) {
  const activo = mismo(actual, destino);
  function ir(e: MouseEvent) {
    // Con Ctrl o Mayús se abre en otra pestaña, como cualquier enlace.
    if (e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    alIr(destino);
  }
  return (
    <li>
      <a
        href={direccion(destino)}
        onClick={ir}
        aria-current={activo ? "page" : undefined}
        className={cn(
          "block rounded-md px-2.5 py-1.5 font-medium outline-none hover:bg-sidebar-accent focus-visible:ring-3 focus-visible:ring-ring/50",
          activo && "bg-sidebar-accent text-sidebar-accent-foreground",
        )}
      >
        {children}
      </a>
    </li>
  );
}
