"use client";

import { ArrowDownIcon, ArrowUpIcon, ChevronsUpDownIcon, SearchIcon } from "lucide-react";
import { memo, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Toggle } from "@/components/ui/toggle";
import { cn } from "@/lib/utils";
import { decimal, mayuscula, reloj, SEPARACION_CORTA_S, type Cruce } from "./datos";
import { Desplegable } from "./desplegable";

type Columna = { clave: keyof Cruce; titulo: string; numerica?: boolean };

const COLUMNAS: Columna[] = [
  { clave: "vehiculo", titulo: "N.º", numerica: true },
  { clave: "segundo", titulo: "Momento", numerica: true },
  { clave: "tipo", titulo: "Tipo" },
  { clave: "sentido", titulo: "Sentido" },
  { clave: "carril", titulo: "Carril", numerica: true },
  { clave: "velocidad_kmh", titulo: "km/h", numerica: true },
  { clave: "separacion_s", titulo: "Con el de delante", numerica: true },
];

function comparar(a: Cruce, b: Cruce, clave: keyof Cruce, baja: boolean) {
  const [x, y] = [a[clave], b[clave]];
  // Los que no tienen dato van siempre al final: en cualquier orden, son los que menos interesan.
  if (x === null || y === null) return Number(x === null) - Number(y === null);
  const orden = typeof x === "string" ? x.localeCompare(String(y), "es") : Number(x) - Number(y);
  return baja ? -orden : orden;
}

// Con `memo` no se redibuja a cada fotograma del vídeo, solo cuando cambian sus datos.
export const Tabla = memo(function Tabla({
  cruces,
  elegido,
  alElegir,
}: {
  cruces: Cruce[];
  elegido: Cruce | null;
  alElegir: (cruce: Cruce) => void;
}) {
  const [numero, setNumero] = useState("");
  const [tipo, setTipo] = useState("");
  const [via, setVia] = useState("");
  const [cerca, setCerca] = useState(false);
  const [orden, setOrden] = useState<{ clave: keyof Cruce; baja: boolean }>({
    clave: "segundo",
    baja: false,
  });

  const unicos = (lista: string[]) =>
    [...new Set(lista)].sort((a, b) => a.localeCompare(b, "es", { numeric: true }));
  const nombreVia = (c: Cruce) => (c.carril === null ? c.sentido : `carril ${c.carril}`);
  const filas = cruces
    .filter(
      (c) =>
        (!numero || String(c.vehiculo).startsWith(numero.trim())) &&
        (!tipo || c.tipo === tipo) &&
        (!via || nombreVia(c) === via) &&
        (!cerca || (c.separacion_s !== null && c.separacion_s < SEPARACION_CORTA_S)),
    )
    .sort((a, b) => comparar(a, b, orden.clave, orden.baja) || a.segundo - b.segundo);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <InputGroup className="w-36">
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput
            inputMode="numeric"
            placeholder="Número"
            aria-label="Buscar por número de vehículo"
            value={numero}
            onChange={(e) => setNumero(e.target.value)}
          />
        </InputGroup>
        <Desplegable
          nombre="Tipo de vehículo"
          valor={tipo}
          alCambiar={setTipo}
          opciones={[
            { valor: "", texto: "Todos los tipos" },
            ...unicos(cruces.map((c) => c.tipo)).map((t) => ({ valor: t, texto: mayuscula(t) })),
          ]}
        />
        <Desplegable
          nombre="Carril"
          valor={via}
          alCambiar={setVia}
          opciones={[
            { valor: "", texto: "Toda la calzada" },
            ...unicos(cruces.map(nombreVia)).map((v) => ({ valor: v, texto: mayuscula(v) })),
          ]}
        />
        {cruces.some((c) => c.separacion_s !== null) && (
          <Toggle variant="outline" pressed={cerca} onPressedChange={setCerca}>
            A menos de {SEPARACION_CORTA_S} s del anterior
          </Toggle>
        )}
        <span className="text-sm text-muted-foreground" role="status">
          {filas.length === cruces.length
            ? `${cruces.length} vehículos`
            : `${filas.length} de ${cruces.length} vehículos`}
        </span>
      </div>

      {filas.length === 0 ? (
        <Empty className="border bg-card">
          <EmptyHeader>
            <EmptyTitle>Ningún vehículo coincide</EmptyTitle>
            <EmptyDescription>Quita alguno de los filtros para ver más.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <div className="max-h-[480px] overflow-auto rounded-lg border bg-card" tabIndex={0} role="region" aria-label="Vehículos">
          <table className="w-full caption-bottom text-sm">
            <TableHeader className="sticky top-0 z-10 bg-muted">
              <TableRow>
                {COLUMNAS.map((c) => {
                  const activa = orden.clave === c.clave;
                  const Icono = !activa ? ChevronsUpDownIcon : orden.baja ? ArrowDownIcon : ArrowUpIcon;
                  return (
                    <TableHead
                      key={c.clave}
                      className={cn(c.numerica && "text-right")}
                      aria-sort={activa ? (orden.baja ? "descending" : "ascending") : "none"}
                    >
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setOrden({ clave: c.clave, baja: activa && !orden.baja })}
                      >
                        {c.titulo}
                        <Icono data-icon="inline-end" />
                      </Button>
                    </TableHead>
                  );
                })}
              </TableRow>
            </TableHeader>
            <TableBody>
              {filas.map((c) => (
                <TableRow
                  key={`${c.vehiculo}-${c.segundo}`}
                  className="cursor-pointer"
                  data-state={c === elegido ? "selected" : undefined}
                  onClick={() => alElegir(c)}
                >
                  <TableCell className="text-right">
                    {/* Un botón de verdad, para poder llegar con el teclado. */}
                    <Button
                      variant="link"
                      size="sm"
                      aria-label={`Ver la ficha del vehículo ${c.vehiculo}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        alElegir(c);
                      }}
                    >
                      {c.vehiculo}
                    </Button>
                  </TableCell>
                  <TableCell className="pr-5 text-right">{reloj(c.segundo)}</TableCell>
                  <TableCell className="pl-5">{mayuscula(c.tipo)}</TableCell>
                  <TableCell className="pl-5">{mayuscula(c.sentido)}</TableCell>
                  <TableCell className="pr-5 text-right">{c.carril ?? "–"}</TableCell>
                  <TableCell className="pr-5 text-right font-semibold">
                    {c.velocidad_kmh === null ? "–" : Math.round(c.velocidad_kmh)}
                  </TableCell>
                  <TableCell className="pr-5 text-right">
                    {c.separacion_s === null ? (
                      "–"
                    ) : c.separacion_s < SEPARACION_CORTA_S ? (
                      <Badge variant="outline">{decimal(c.separacion_s)} s</Badge>
                    ) : (
                      `${decimal(c.separacion_s)} s`
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </table>
        </div>
      )}
    </div>
  );
});
