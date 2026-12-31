"use client";

import { memo, type ReactNode } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  distanciaAlDelante,
  duracion,
  entero,
  kmh,
  LARGOS,
  mayuscula,
  mediana,
  percentil,
  velocidades,
  type Cruce,
} from "./datos";
import { MARGEN } from "./explicacion";

type Medidas = {
  porHora: number;
  densidad: number | null;
  v85: number | null;
  sobreLimite: number;
  sobreMargen: number;
  distancia: number | null;
  pesados: number;
};

export function medir(cruces: Cruce[], segundos: number, limite: number | null): Medidas {
  const porHora = (cruces.length * 3600) / segundos;
  const medidas = velocidades(cruces);
  // La densidad sale de la media armónica: un coche lento ocupa la calzada más tiempo que uno rápido.
  const media = medidas.length / medidas.reduce((suma, v) => suma + 1 / v, 0);
  return {
    porHora,
    densidad: medidas.length ? porHora / media : null,
    v85: percentil(medidas, 0.85),
    sobreLimite: limite === null ? 0 : medidas.filter((v) => v > limite).length,
    sobreMargen: limite === null ? 0 : medidas.filter((v) => v > limite * (1 + MARGEN)).length,
    distancia: mediana(cruces.map(distanciaAlDelante).filter((d) => d !== null)),
    pesados: cruces.filter((c) => LARGOS.has(c.tipo)).length / cruces.length,
  };
}

/** Cómo circula el tráfico en cada carril, o en cada sentido si la escena no está calibrada. */
export const Trafico = memo(function Trafico({
  cruces,
  segundos,
  limite,
}: {
  cruces: Cruce[];
  segundos: number;
  limite: number | null;
}) {
  const vias = new Map<string, Cruce[]>();
  for (const c of cruces) {
    const nombre = c.carril === null ? c.sentido : `carril ${c.carril}`;
    vias.set(nombre, [...(vias.get(nombre) ?? []), c]);
  }
  const filas = [...vias].sort(([a], [b]) => a.localeCompare(b, "es", { numeric: true }));
  if (filas.length > 1) filas.push(["toda la calzada", cruces]);
  const medidas = filas.map(([nombre, suyos]) => ({ nombre, ...medir(suyos, segundos, limite) }));
  const conVelocidad = velocidades(cruces).length > 0;
  const conDistancia = medidas.some((m) => m.distancia !== null);
  const conLimite = conVelocidad && limite !== null;
  const claro = limite === null ? 0 : Math.round(limite * (1 + MARGEN));

  return (
    <Card>
      <CardHeader>
        <CardTitle>Comparación por {cruces.some((c) => c.carril !== null) ? "carril" : "sentido"}</CardTitle>
        <CardDescription>
          Calculado con {duracion(segundos)} de vídeo.
          {conVelocidad
            ? " Usa la velocidad estimada, sin validar."
            : " Faltan los datos que dependen de la velocidad porque la escena no está calibrada."}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Vía</TableHead>
              <TableHead className="text-right">Vehículos por hora</TableHead>
              {conVelocidad && <TableHead className="text-right">Vehículos por km</TableHead>}
              {conVelocidad && <TableHead className="text-right">El 85 % no supera</TableHead>}
              {conLimite && <TableHead className="text-right">Por encima de {limite} km/h</TableHead>}
              {conDistancia && <TableHead className="text-right">Con el de delante</TableHead>}
              <TableHead className="text-right">Pesados</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {medidas.map((m, i) => (
              <TableRow
                key={m.nombre}
                className={i > 0 && i === medidas.length - 1 ? "font-semibold" : undefined}
              >
                <TableCell>{mayuscula(m.nombre)}</TableCell>
                <Cifra>{entero(m.porHora)}</Cifra>
                {conVelocidad && <Cifra>{m.densidad === null ? "–" : entero(m.densidad)}</Cifra>}
                {conVelocidad && <Cifra>{m.v85 === null ? "–" : kmh(m.v85)}</Cifra>}
                {conLimite && (
                  <Cifra>
                    {m.sobreLimite}
                    <span className="ml-2 font-normal text-muted-foreground">
                      ({m.sobreMargen} superan {claro})
                    </span>
                  </Cifra>
                )}
                {conDistancia && (
                  <Cifra>{m.distancia === null ? "–" : `${entero(m.distancia)} m`}</Cifra>
                )}
                <Cifra>{entero(m.pesados * 100)} %</Cifra>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <details>
          <summary className="py-1 font-medium text-primary">Qué significa cada dato</summary>
          <dl className="grid gap-3 pt-2 sm:grid-cols-2">
            <Significado nombre="Vehículos por hora">
              Los que pasarían en una hora si el tráfico siguiera como en el vídeo. Cuanto más corto
              es el vídeo, menos fiable.
            </Significado>
            {conVelocidad && (
              <>
                <Significado nombre="Vehículos por km">
                  Los que hay a la vez en un kilómetro. Si sube mientras baja la velocidad, se está
                  formando un atasco.
                </Significado>
                <Significado nombre="El 85 % no supera">
                  La velocidad que respetan 85 de cada 100 vehículos. Es la referencia habitual en los
                  estudios de tráfico.
                </Significado>
              </>
            )}
            {conLimite && (
              <Significado nombre={`Por encima de ${limite} km/h`}>
                El límite de esta vía es {limite}. La estimación puede fallar un {MARGEN * 100} %, así
                que solo son claros los que superan {claro}.
              </Significado>
            )}
            {conDistancia && (
              <Significado nombre="Con el de delante">
                Metros hasta el vehículo anterior del mismo carril, contando el largo de un vehículo.
                Es el valor central.
              </Significado>
            )}
            <Significado nombre="Pesados">
              Camiones y autobuses. Un camión con remolque puede contar más de una vez.
            </Significado>
          </dl>
        </details>
      </CardContent>
    </Card>
  );
});

function Cifra({ children }: { children: ReactNode }) {
  return <TableCell className="text-right">{children}</TableCell>;
}

function Significado({ nombre, children }: { nombre: string; children: ReactNode }) {
  return (
    <div>
      <dt className="font-semibold">{nombre}</dt>
      <dd className="text-muted-foreground">{children}</dd>
    </div>
  );
}
