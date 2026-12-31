"use client";

import { CircleHelpIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { decimal, kmh, reloj, type Cruce, type Punto } from "./datos";

// Los mismos valores que `velocidad.py` y que el margen explicado en PLAN.md, fase 3.
const VENTANA_S = 1;
export const MARGEN = 0.1;

export function ComoSeCalcula({
  cruce,
  recorrido,
}: {
  cruce?: Cruce;
  recorrido?: Punto[] | null;
}) {
  const ejemplo = cruce && recorrido ? buscarEjemplo(cruce, recorrido) : null;
  return (
    <Dialog>
      <DialogTrigger render={<Button variant="outline" size="sm" className="self-start" />}>
        <CircleHelpIcon data-icon="inline-start" />
        Cómo se calcula
      </DialogTrigger>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Cómo se calcula la velocidad</DialogTitle>
          <DialogDescription>
            No hay ningún radar: sale solo de la imagen. Por eso es una estimación.
          </DialogDescription>
        </DialogHeader>
        <Dibujo />
        <ol className="flex list-decimal flex-col gap-3 pl-5 marker:font-semibold">
          <Paso titulo="Se sigue cada vehículo">
            En cada imagen se apunta dónde tocan el suelo sus ruedas.
          </Paso>
          <Paso titulo="Los píxeles se pasan a metros">
            A lo lejos, un coche avanza pocos píxeles aunque vaya rápido. Con un rectángulo de
            calzada de medidas conocidas, la imagen se convierte en una vista desde arriba, donde las
            distancias sí son reales.
          </Paso>
          <Paso titulo="Se mide cuánto avanza en un segundo">
            Se usan todas sus posiciones del último segundo, no solo la primera y la última, para que
            un temblor de la imagen no cambie el resultado.
          </Paso>
          <Paso titulo="Se elige el valor central">
            Se repite en cada imagen del tramo. La cifra final es la mediana de todas las medidas.
          </Paso>
        </ol>
        {ejemplo && cruce && cruce.velocidad_kmh !== null && (
          <section className="rounded-lg bg-muted p-4">
            <h3 className="font-semibold">
              La cuenta con el {cruce.tipo} {cruce.vehiculo}
            </h3>
            <p className="mt-1">
              Hacia {reloj(ejemplo.segundo)} avanza {decimal(ejemplo.metros)} metros en{" "}
              {decimal(ejemplo.segundos, 2)} segundos.
            </p>
            <p className="my-2 text-lg font-bold">
              {decimal(ejemplo.metros)} ÷ {decimal(ejemplo.segundos, 2)} × 3,6 ={" "}
              {decimal((ejemplo.metros / ejemplo.segundos) * 3.6)} km/h
            </p>
            <p>
              Multiplicar por 3,6 pasa de metros por segundo a km/h. Con todas las medidas del tramo,
              el resultado final es {kmh(cruce.velocidad_kmh)}.
            </p>
          </section>
        )}
        <section className="flex flex-col gap-2">
          <h3 className="font-semibold">Cuánto puede fallar</h3>
          <p>
            En la cámara de Oslo calculamos un margen orientativo del {MARGEN * 100} %:{" "}
            {margen(cruce?.velocidad_kmh ?? 80)}. Las medidas salen de las marcas viales oficiales de
            Noruega; nadie ha medido esa calzada en persona.
          </p>
          <p>
            Si la escala falla, falla casi igual para todos. Por eso es más fiable comparar dos
            vehículos que fijarse en la cifra exacta.
          </p>
          <p>
            Falta comprobarlo con un coche que lleve una velocidad conocida. Hasta entonces, la verás
            como «estimada, sin validar».
          </p>
        </section>
      </DialogContent>
    </Dialog>
  );
}

const margen = (velocidad: number) =>
  `${Math.round(velocidad)} km/h podrían ser entre ${Math.round(velocidad * (1 - MARGEN))} y ${Math.round(velocidad * (1 + MARGEN))}`;

/** El segundo del recorrido cuya velocidad más se parece a la final. */
function buscarEjemplo(cruce: Cruce, recorrido: Punto[]) {
  if (cruce.velocidad_kmh === null || cruce.dudoso) return null;
  const medidos = recorrido.filter((p) => p.distancia_m !== null);
  let mejor: { segundo: number; metros: number; segundos: number; diferencia: number } | null = null;
  for (const fin of medidos) {
    if (fin.velocidad_kmh === null) continue;
    const inicio = medidos.find((p) => fin.segundo - p.segundo <= VENTANA_S + 1e-6)!;
    const segundos = fin.segundo - inicio.segundo;
    if (segundos < VENTANA_S * 0.9) continue;
    const diferencia = Math.abs(fin.velocidad_kmh - cruce.velocidad_kmh);
    if (!mejor || diferencia < mejor.diferencia) {
      const metros = Math.abs(fin.distancia_m! - inicio.distancia_m!);
      mejor = { segundo: inicio.segundo, metros, segundos, diferencia };
    }
  }
  return mejor;
}

function Paso({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <li>
      <strong className="font-semibold">{titulo}.</strong> {children}
    </li>
  );
}

const POSICIONES = [0.08, 0.29, 0.5, 0.71, 0.92];

/** Las mismas cinco posiciones, separadas por el mismo tiempo, en las dos vistas. */
function Dibujo() {
  // `avance` va de 0 (cerca) a 1 (lejos). Lo lejano se encoge como en una cámara.
  const enCamara = (lado: number, avance: number) => {
    const escala = 1 / (1 + 2.4 * avance);
    return [150 + lado * 120 * escala, 40 + 150 * ((escala - 1 / 3.4) / (1 - 1 / 3.4))] as const;
  };
  const esquinas = [enCamara(-1, 1), enCamara(1, 1), enCamara(1, 0), enCamara(-1, 0)];
  return (
    <figure className="flex flex-col gap-2">
      <div className="grid grid-cols-2 gap-3">
        <Vista titulo="Lo que ve la cámara">
          <polygon points={esquinas.map((p) => p.join(",")).join(" ")} className="calzada" />
          <line
            x1={enCamara(0, 1)[0]}
            y1={enCamara(0, 1)[1]}
            x2={enCamara(0, 0)[0]}
            y2={enCamara(0, 0)[1]}
            className="linea"
          />
          {POSICIONES.map((avance) => {
            const [x, y] = enCamara(0.5, avance);
            return <circle key={avance} cx={x} cy={y} r={5} fill="var(--senal)" />;
          })}
        </Vista>
        <Vista titulo="La misma calzada desde arriba">
          <rect x={95} y={40} width={110} height={150} className="calzada" />
          <line x1={150} y1={40} x2={150} y2={190} className="linea" />
          {POSICIONES.map((avance) => (
            <circle key={avance} cx={177} cy={190 - 150 * avance} r={5} fill="var(--senal)" />
          ))}
        </Vista>
      </div>
      <figcaption className="text-muted-foreground">
        Un coche a velocidad constante. En la cámara los puntos se juntan a lo lejos; desde arriba
        están a la misma distancia.
      </figcaption>
    </figure>
  );
}

function Vista({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <div className="rounded-lg border p-3">
      <p className="text-center font-medium">{titulo}</p>
      <svg viewBox="0 25 300 180" className="w-full" aria-hidden>
        {children}
      </svg>
    </div>
  );
}
