"use client";

import { memo } from "react";
import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { COLORES, mayuscula, reloj, velocidades, type Cruce } from "./datos";

const TRAMO_KMH = 5;

type Fila = { etiqueta: string; detalle: string } & Record<string, number | string>;

export const Graficas = memo(function Graficas({ cruces, segundos }: { cruces: Cruce[]; segundos: number }) {
  const sentidos = [...new Set(cruces.map((c) => c.sentido))].sort();
  // Las claves van sin espacios porque se usan como nombre de variable CSS.
  const config: ChartConfig = Object.fromEntries(
    sentidos.map((s, i) => [`s${i}`, { label: mayuscula(s), color: COLORES[i % COLORES.length]! }]),
  );
  const contar = (cumple: (c: Cruce) => boolean) =>
    Object.fromEntries(
      sentidos.map((s, i) => [`s${i}`, cruces.filter((c) => c.sentido === s && cumple(c)).length]),
    );

  const paso = segundos >= 120 ? 60 : 10;
  // El margen evita un tramo vacío al final: los FPS reales no son exactos (24,99997).
  const cuantos = Math.max(1, Math.ceil(segundos / paso - 0.1));
  const porTiempo: Fila[] = Array.from({ length: cuantos }, (_, n) => ({
    etiqueta: reloj(n * paso),
    detalle: `De ${reloj(n * paso)} a ${reloj(Math.min(segundos, (n + 1) * paso))}`,
    ...contar((c) => Math.min(cuantos - 1, Math.floor(c.segundo / paso)) === n),
  }));

  const medidas = velocidades(cruces);
  const desde = medidas.length ? Math.floor(Math.min(...medidas) / TRAMO_KMH) : 0;
  const hasta = medidas.length ? Math.floor(Math.max(...medidas) / TRAMO_KMH) : 0;
  const porVelocidad: Fila[] = Array.from({ length: hasta - desde + 1 }, (_, i) => {
    const minimo = (desde + i) * TRAMO_KMH;
    return {
      etiqueta: String(minimo),
      detalle: `De ${minimo} a ${minimo + TRAMO_KMH} km/h`,
      ...contar(
        (c) =>
          c.velocidad_kmh !== null &&
          c.velocidad_kmh >= minimo &&
          c.velocidad_kmh < minimo + TRAMO_KMH,
      ),
    };
  });

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Vehículos {paso === 60 ? "por minuto" : "cada 10 segundos"}</CardTitle>
          <CardDescription>Según el momento en que cruzan la línea.</CardDescription>
        </CardHeader>
        <CardContent>
          <Barras datos={porTiempo} config={config} primera="Tramo" />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Reparto de velocidades</CardTitle>
          <CardDescription>
            {medidas.length
              ? "Vehículos en cada tramo de 5 km/h. Velocidad estimada, sin validar."
              : "Esta escena no está calibrada, así que no hay velocidades."}
          </CardDescription>
        </CardHeader>
        {medidas.length > 0 && (
          <CardContent>
            <Barras datos={porVelocidad} config={config} primera="Velocidad" />
          </CardContent>
        )}
      </Card>
    </div>
  );
});

function Barras({ datos, config, primera }: { datos: Fila[]; config: ChartConfig; primera: string }) {
  const claves = Object.keys(config);
  return (
    <div className="flex flex-col gap-2">
      <ChartContainer config={config} className="aspect-auto h-64 w-full">
        <BarChart data={datos} margin={{ top: 8, right: 4, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} />
          <XAxis dataKey="etiqueta" tickLine={false} axisLine={false} />
          <YAxis width={30} tickLine={false} axisLine={false} allowDecimals={false} />
          <ChartTooltip
            content={<ChartTooltipContent labelFormatter={(_, filas) => filas[0]?.payload.detalle} />}
          />
          <ChartLegend content={<ChartLegendContent />} />
          {claves.map((clave, i) => (
            <Bar
              key={clave}
              dataKey={clave}
              stackId="todos"
              fill={`var(--color-${clave})`}
              stroke="var(--card)"
              strokeWidth={1}
              maxBarSize={56}
              radius={i === claves.length - 1 ? [4, 4, 0, 0] : 0}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      </ChartContainer>
      <details>
        <summary className="py-1 font-medium text-primary">Ver los datos en una tabla</summary>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{primera}</TableHead>
              {claves.map((c) => (
                <TableHead key={c} className="text-right">
                  {config[c]!.label}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {datos.map((d) => (
              <TableRow key={d.detalle}>
                <TableCell>{d.detalle}</TableCell>
                {claves.map((c) => (
                  <TableCell key={c} className="text-right">
                    {d[c]}
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </details>
    </div>
  );
}
