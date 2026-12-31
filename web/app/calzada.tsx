"use client";

import { useState, type CSSProperties, type KeyboardEvent, type MouseEvent } from "react";
import { cn } from "@/lib/utils";
import { COLORES, contar, kmh, LARGOS, mayuscula, mediana, reloj, velocidades, type Cruce } from "./datos";

type Via = { nombre: string; sentido: string; cruces: Cruce[] };

const COLUMNAS = "grid grid-cols-[150px_minmax(0,1fr)]";

/** Una vía por carril. Si la escena no está calibrada, una por sentido. */
function separarVias(cruces: Cruce[]): Via[] {
  const vias = new Map<string, Cruce[]>();
  for (const c of cruces) {
    const nombre = c.carril === null ? c.sentido : `Carril ${c.carril}`;
    vias.set(nombre, [...(vias.get(nombre) ?? []), c]);
  }
  return [...vias]
    .map(([nombre, suyos]) => ({
      nombre,
      sentido: contar(suyos, (c) => c.sentido)[0]![0],
      cruces: suyos,
    }))
    .sort((a, b) => a.nombre.localeCompare(b.nombre, "es", { numeric: true }));
}

const describir = (c: Cruce) =>
  `${c.tipo} ${c.vehiculo}, ${reloj(c.segundo)}` +
  (c.velocidad_kmh === null ? "" : `, ${kmh(c.velocidad_kmh)}`);

type Comun = {
  sentidos: string[];
  duracion: number;
  instante: number | null;
  elegido: Cruce | null;
  alElegir: (cruce: Cruce) => void;
};

export function Calzada({ cruces, ...resto }: Omit<Comun, "sentidos"> & { cruces: Cruce[] }) {
  // En orden alfabético, como en el resto del panel: el color de cada sentido es siempre el mismo.
  const comun = { ...resto, sentidos: [...new Set(cruces.map((c) => c.sentido))].sort() };
  const { duracion } = comun;
  const vias = separarVias(cruces);
  const paso = duracion > 1200 ? 300 : duracion > 150 ? 60 : 10;
  const marcas = Array.from({ length: Math.floor(duracion / paso) + 1 }, (_, i) => i * paso);

  return (
    <div className="overflow-x-auto pb-1">
      <div className="min-w-[640px] pt-6 pr-1">
        {vias.map((via, i) => (
          <Fila
            key={via.nombre}
            via={via}
            separada={i > 0 && via.sentido !== vias[i - 1]!.sentido}
            {...comun}
          />
        ))}
        <div className={COLUMNAS} aria-hidden>
          <div className="relative col-start-2 h-6 text-xs text-muted-foreground">
            {marcas.map((s, i) => (
              <span
                key={s}
                className={cn(
                  "absolute top-1.5",
                  i > 0 && (s > duracion - paso / 4 ? "-translate-x-full" : "-translate-x-1/2"),
                )}
                style={{ left: `${Math.min(100, (s / duracion) * 100)}%` }}
              >
                {reloj(s)}
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function Fila({
  via,
  separada,
  sentidos,
  duracion,
  instante,
  elegido,
  alElegir,
}: Comun & { via: Via; separada: boolean }) {
  const [activo, setActivo] = useState<Cruce | null>(null);
  const izquierda = (s: number) => `${(s / duracion) * 100}%`;
  const habitual = mediana(velocidades(via.cruces));
  const suyo = via.cruces.find((c) => c === elegido) ?? null;

  // Se busca el más cercano al puntero: acertar en un trazo de 5 px sería difícil.
  function masCercano(e: MouseEvent<HTMLDivElement>) {
    const caja = e.currentTarget.getBoundingClientRect();
    const segundo = ((e.clientX - caja.left) / caja.width) * duracion;
    return via.cruces.reduce((a, b) =>
      Math.abs(b.segundo - segundo) < Math.abs(a.segundo - segundo) ? b : a,
    );
  }

  function teclear(e: KeyboardEvent) {
    const ultimo = via.cruces.length - 1;
    const actual = via.cruces.indexOf(activo ?? suyo ?? via.cruces[0]!);
    const destino = {
      ArrowRight: Math.min(ultimo, actual + 1),
      ArrowLeft: Math.max(0, actual - 1),
      Home: 0,
      End: ultimo,
    }[e.key];
    if (destino !== undefined) setActivo(via.cruces[destino]!);
    else if (e.key === "Enter" || e.key === " ") alElegir(via.cruces[actual]!);
    else return;
    e.preventDefault();
  }

  const senalado = activo ?? suyo ?? via.cruces[0]!;
  return (
    <div className={cn(COLUMNAS, "items-center py-1", separada && "mt-3")}>
      <div className="flex flex-col justify-center pr-3 text-xs leading-snug text-muted-foreground">
        <strong className="text-sm text-foreground">{mayuscula(via.nombre)}</strong>
        <span>
          {via.nombre === via.sentido
            ? `${via.cruces.length} ${via.cruces.length === 1 ? "vehículo" : "vehículos"}`
            : mayuscula(via.sentido)}
          {habitual !== null && `, ${kmh(habitual)}`}
        </span>
      </div>
      <div
        className="via"
        style={{ "--tono": COLORES[sentidos.indexOf(via.sentido) % COLORES.length] } as CSSProperties}
        role="slider"
        tabIndex={0}
        aria-label={`Vehículos de ${via.nombre}, ${via.sentido}`}
        aria-valuemin={1}
        aria-valuemax={via.cruces.length}
        aria-valuenow={via.cruces.indexOf(senalado) + 1}
        aria-valuetext={describir(senalado)}
        onPointerMove={(e) => setActivo(masCercano(e))}
        onPointerLeave={() => setActivo(null)}
        onClick={(e) => alElegir(masCercano(e))}
        onBlur={() => setActivo(null)}
        onKeyDown={teclear}
      >
        {via.cruces.map((c) => (
          <i
            key={`${c.vehiculo}-${c.segundo}`}
            className={LARGOS.has(c.tipo) ? "largo" : undefined}
            data-activo={c === activo || undefined}
            data-elegido={c === suyo || undefined}
            style={{ left: izquierda(c.segundo) }}
          />
        ))}
        {instante !== null && <b style={{ left: izquierda(Math.min(instante, duracion)) }} />}
        {activo && (
          <div
            className={cn(
              "pointer-events-none absolute bottom-[calc(100%-10px)] z-10 rounded-md border bg-popover px-2.5 py-1.5 text-sm whitespace-nowrap shadow-md",
              activo.segundo > duracion / 2 && "-translate-x-full",
            )}
            style={{ left: izquierda(activo.segundo) }}
          >
            {activo.velocidad_kmh !== null && <strong>{kmh(activo.velocidad_kmh)} </strong>}
            {activo.tipo} {activo.vehiculo}, {reloj(activo.segundo)}
          </div>
        )}
      </div>
    </div>
  );
}
