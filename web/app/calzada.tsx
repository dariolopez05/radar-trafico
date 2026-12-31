"use client";

import { useState, type KeyboardEvent, type PointerEvent } from "react";
import { cantidad, contar, kmh, mayuscula, mediana, reloj, velocidades, type Cruce } from "./datos";

type Via = { nombre: string; sentido: string; cruces: Cruce[] };

const LARGOS = new Set(["camión", "autobús"]);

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

function describir(c: Cruce) {
  return `${reloj(c.segundo)}, ${c.tipo}${c.velocidad_kmh === null ? "" : `, ${kmh(c.velocidad_kmh)}`}`;
}

export function Calzada({
  cruces,
  duracion,
  instante,
  alElegir,
}: {
  cruces: Cruce[];
  duracion: number;
  instante: number | null;
  alElegir: ((segundo: number) => void) | null;
}) {
  const vias = separarVias(cruces);
  const paso = duracion > 1200 ? 300 : duracion > 150 ? 60 : 10;
  const marcas = Array.from({ length: Math.floor(duracion / paso) + 1 }, (_, i) => i * paso);
  const posicion = (s: number) => `${Math.min(100, (s / duracion) * 100)}%`;

  return (
    <div className="calzada-marco" tabIndex={-1}>
      <div className="calzada">
        {vias.map((via, i) => (
          <Fila
            key={via.nombre}
            via={via}
            mediana={via.sentido !== vias[i - 1]?.sentido && i > 0}
            duracion={duracion}
            instante={instante}
            alElegir={alElegir}
          />
        ))}
        <div className="calzada-eje" aria-hidden>
          <div>
            {marcas.map((s) => (
              <span key={s} style={{ left: posicion(s) }}>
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
  mediana: conMediana,
  duracion,
  instante,
  alElegir,
}: {
  via: Via;
  mediana: boolean;
  duracion: number;
  instante: number | null;
  alElegir: ((segundo: number) => void) | null;
}) {
  const [activo, setActivo] = useState<number | null>(null);
  const elegido = activo === null ? undefined : via.cruces[activo];
  const izquierda = (s: number) => `${(s / duracion) * 100}%`;

  // Se busca el más cercano al puntero: acertar en un trazo de 5 px sería difícil.
  function acercar(e: PointerEvent<HTMLDivElement>) {
    const caja = e.currentTarget.getBoundingClientRect();
    const segundo = ((e.clientX - caja.left) / caja.width) * duracion;
    let mejor = 0;
    via.cruces.forEach((c, i) => {
      if (Math.abs(c.segundo - segundo) < Math.abs(via.cruces[mejor]!.segundo - segundo)) mejor = i;
    });
    setActivo(mejor);
    return via.cruces[mejor]!;
  }

  function teclear(e: KeyboardEvent) {
    const ultimo = via.cruces.length - 1;
    const actual = activo ?? 0;
    const destino = {
      ArrowRight: Math.min(ultimo, actual + 1),
      ArrowLeft: Math.max(0, actual - 1),
      Home: 0,
      End: ultimo,
    }[e.key];
    if (destino !== undefined) setActivo(destino);
    else if ((e.key === "Enter" || e.key === " ") && elegido) alElegir?.(elegido.segundo);
    else return;
    e.preventDefault();
  }

  const habitual = mediana(velocidades(via.cruces));
  const nota = `${via.nombre}, ${via.sentido}`;
  return (
    <div className={conMediana ? "fila fila-mediana" : "fila"}>
      <div className="fila-datos">
        <strong>{mayuscula(via.nombre)}</strong>
        {via.nombre !== via.sentido && <span>{via.sentido}</span>}
        <span>
          {via.cruces.length} {via.cruces.length === 1 ? "vehículo" : "vehículos"}
          {habitual !== null && `, ${kmh(habitual)}`}
        </span>
      </div>
      <div
        className="via"
        role="slider"
        tabIndex={0}
        aria-label={`Vehículos de ${nota}`}
        aria-valuemin={1}
        aria-valuemax={via.cruces.length}
        aria-valuenow={(activo ?? 0) + 1}
        aria-valuetext={describir(via.cruces[activo ?? 0]!)}
        onPointerMove={acercar}
        onPointerLeave={() => setActivo(null)}
        onClick={(e) => alElegir?.(acercar(e as unknown as PointerEvent<HTMLDivElement>).segundo)}
        onFocus={(e) => e.currentTarget.matches(":focus-visible") && setActivo(activo ?? 0)}
        onBlur={() => setActivo(null)}
        onKeyDown={teclear}
      >
        {via.cruces.map((c, i) => (
          <i
            key={`${c.vehiculo}-${c.segundo}`}
            className={LARGOS.has(c.tipo) ? "largo" : undefined}
            data-activo={i === activo || undefined}
            style={{ left: izquierda(c.segundo) }}
          />
        ))}
        {instante !== null && <b style={{ left: izquierda(Math.min(instante, duracion)) }} />}
        {elegido && (
          <div
            className="aviso"
            data-lado={elegido.segundo > duracion / 2 ? "izquierda" : "derecha"}
            style={{ left: izquierda(elegido.segundo) }}
          >
            {elegido.velocidad_kmh !== null && <strong>{kmh(elegido.velocidad_kmh)} </strong>}
            {elegido.tipo} en {reloj(elegido.segundo)}
          </div>
        )}
      </div>
    </div>
  );
}

export function resumenTipos(cruces: Cruce[]) {
  return contar(cruces, (c) => c.tipo)
    .map(([tipo, n]) => cantidad(n, tipo))
    .join(", ");
}
