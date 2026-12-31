"use client";

import { ChevronLeftIcon, ChevronRightIcon, PlayIcon, XIcon } from "lucide-react";
import type { ReactNode } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, XAxis, YAxis } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ChartContainer, ChartTooltip, ChartTooltipContent } from "@/components/ui/chart";
import {
  decimal,
  distanciaAlDelante,
  kmh,
  mayuscula,
  mediana,
  reloj,
  SEPARACION_CORTA_S,
  velocidades,
  type Cruce,
  type Punto,
} from "./datos";
import { ComoSeCalcula } from "./explicacion";

export function Ficha({
  cruce,
  todos,
  recorrido,
  alElegir,
  alVer,
  alCerrar,
}: {
  cruce: Cruce;
  todos: Cruce[];
  recorrido: Punto[] | null;
  alElegir: (cruce: Cruce) => void;
  alVer: (() => void) | null;
  alCerrar: () => void;
}) {
  const indice = todos.indexOf(cruce);
  const anterior = todos[indice - 1];
  const siguiente = todos[indice + 1];
  const distancia = distanciaAlDelante(cruce);
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg font-semibold">
          {mayuscula(cruce.tipo)} {cruce.vehiculo}
        </CardTitle>
        <CardDescription>
          {mayuscula(cruce.sentido)}, cruzó la línea en {reloj(cruce.segundo)}
        </CardDescription>
        <CardAction>
          <Button variant="ghost" size="icon" onClick={alCerrar} aria-label="Cerrar la ficha">
            <XIcon />
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <Velocidad cruce={cruce} todos={todos} />
        {recorrido && <Perfil recorrido={recorrido} habitual={cruce.velocidad_kmh} />}
        {cruce.velocidad_kmh !== null && <ComoSeCalcula cruce={cruce} recorrido={recorrido} />}
        <dl className="grid grid-cols-2 gap-x-4 gap-y-3">
          <Dato nombre="Carril">
            {cruce.carril === null
              ? "Sin datos"
              : cruce.carril === cruce.carril_inicial
                ? cruce.carril
                : `Cambia del ${cruce.carril_inicial} al ${cruce.carril}`}
          </Dato>
          <Dato nombre="Con el de delante">
            {cruce.separacion_s === null ? (
              "Sin datos"
            ) : (
              <span className="flex flex-wrap items-center gap-2">
                {decimal(cruce.separacion_s)} s{distancia !== null && `, unos ${Math.round(distancia)} m`}
                {cruce.separacion_s < SEPARACION_CORTA_S && <Badge variant="outline">Muy cerca</Badge>}
              </span>
            )}
          </Dato>
          <Dato nombre="Se le ve">
            De {reloj(cruce.aparece)} a {reloj(cruce.desaparece)}
          </Dato>
          <Dato nombre="Tramo medido">
            {cruce.recorrido_m === null ? "Sin datos" : `${decimal(cruce.recorrido_m)} m`}
          </Dato>
        </dl>
        {cruce.dudoso ? (
          <p className="text-muted-foreground">
            Datos dudosos: el seguimiento dio un salto. Suele pasar con camiones con remolque o con
            dos vehículos muy juntos.
          </p>
        ) : (
          cruce.separacion_s !== null &&
          cruce.separacion_s < 0.6 && (
            <p className="text-muted-foreground">
              Está tan cerca que podría ser el remolque del anterior contado aparte.
            </p>
          )
        )}
      </CardContent>
      <CardFooter className="gap-2">
        {alVer && (
          <Button className="mr-auto" onClick={alVer}>
            <PlayIcon data-icon="inline-start" />
            Ver en el vídeo
          </Button>
        )}
        <Button
          variant="outline"
          size="icon"
          disabled={!anterior}
          onClick={() => anterior && alElegir(anterior)}
          aria-label="Vehículo anterior"
        >
          <ChevronLeftIcon />
        </Button>
        <Button
          variant="outline"
          size="icon"
          disabled={!siguiente}
          onClick={() => siguiente && alElegir(siguiente)}
          aria-label="Vehículo siguiente"
        >
          <ChevronRightIcon />
        </Button>
      </CardFooter>
    </Card>
  );
}

function Velocidad({ cruce, todos }: { cruce: Cruce; todos: Cruce[] }) {
  if (cruce.velocidad_kmh === null) {
    return <p className="text-muted-foreground">Sin velocidad: no hay medidas suficientes.</p>;
  }
  const vecinos = todos.filter((c) => c.carril === cruce.carril && c.sentido === cruce.sentido);
  const habitual = mediana(velocidades(vecinos));
  const diferencia = habitual === null ? 0 : Math.round(cruce.velocidad_kmh - habitual);
  const donde = cruce.carril === null ? "su sentido" : "su carril";
  return (
    <div>
      <p className="text-3xl font-semibold">{kmh(cruce.velocidad_kmh)}</p>
      <p>
        {diferencia === 0
          ? `Como lo habitual en ${donde}`
          : `${Math.abs(diferencia)} km/h ${diferencia > 0 ? "más" : "menos"} de lo habitual en ${donde}`}
      </p>
      <p className="text-muted-foreground">
        {cruce.velocidad_minima !== null &&
          cruce.velocidad_maxima !== null &&
          `Entre ${Math.round(cruce.velocidad_minima)} y ${Math.round(cruce.velocidad_maxima)} km/h. `}
        Estimada, sin validar.
      </p>
    </div>
  );
}

function Perfil({ recorrido, habitual }: { recorrido: Punto[]; habitual: number | null }) {
  // En metros recorridos desde que se le ve, vaya en el sentido que vaya.
  const salida = recorrido.find((p) => p.distancia_m !== null)?.distancia_m ?? 0;
  const datos = recorrido
    .filter((p) => p.velocidad_kmh !== null && p.distancia_m !== null)
    .map((p) => ({ metros: Math.abs(p.distancia_m! - salida), velocidad: p.velocidad_kmh! }))
    .sort((a, b) => a.metros - b.metros);
  if (datos.length < 2) return null;
  const valores = datos.map((d) => d.velocidad);
  // Al menos 20 km/h de alto: si no, un temblor de 1 km/h parecería un frenazo.
  const centro = (Math.min(...valores) + Math.max(...valores)) / 2;
  const mitad = Math.max(10, (Math.max(...valores) - Math.min(...valores)) / 2 + 2);
  const abajo = Math.max(0, Math.floor((centro - mitad) / 10) * 10);
  const arriba = Math.ceil((centro + mitad) / 10) * 10;
  const hasta = (desde: number, fin: number, paso: number) =>
    Array.from({ length: Math.floor((fin - desde) / paso) + 1 }, (_, i) => desde + i * paso);
  const metros = datos.at(-1)!.metros;
  return (
    <figure className="flex flex-col gap-1">
      <figcaption className="font-medium">Velocidad a lo largo del tramo</figcaption>
      <ChartContainer
        className="aspect-auto h-36 w-full"
        config={{ velocidad: { label: "km/h", color: "var(--chart-1)" } }}
      >
        <LineChart data={datos} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} />
          <XAxis
            dataKey="metros"
            type="number"
            domain={[0, "dataMax"]}
            ticks={hasta(0, metros, metros > 60 ? 20 : metros > 25 ? 10 : 5)}
            tickLine={false}
            axisLine={false}
            tickFormatter={(m: number) => `${Math.round(m)} m`}
          />
          <YAxis domain={[abajo, arriba]} width={34} tickLine={false} axisLine={false} ticks={hasta(abajo, arriba, arriba - abajo > 50 ? 20 : 10)} />
          {habitual !== null && <ReferenceLine y={habitual} stroke="var(--muted-foreground)" strokeDasharray="4 4" />}
          <ChartTooltip
            content={
              <ChartTooltipContent
                hideIndicator
                labelFormatter={(_, filas) => `A ${decimal(filas[0]?.payload.metros ?? 0)} m`}
                formatter={(v) => <strong>{decimal(Number(v))} km/h</strong>}
              />
            }
          />
          <Line
            dataKey="velocidad"
            type="monotone"
            stroke="var(--color-velocidad)"
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ChartContainer>
    </figure>
  );
}

function Dato({ nombre, children }: { nombre: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-muted-foreground">{nombre}</dt>
      <dd className="font-semibold">{children}</dd>
    </div>
  );
}
