import type { ReactNode } from "react";

export type Indicador = { nombre: string; valor: ReactNode; detalle?: ReactNode };

/** Las cifras principales en una sola franja, para compararlas de un vistazo. */
export function Indicadores({ datos }: { datos: Indicador[] }) {
  return (
    // El fondo asoma por los huecos de 1 px: así las líneas casan aunque cambie el n.º de columnas.
    <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border sm:flex">
      {datos.map((d) => (
        <div key={d.nombre} className="flex min-w-0 flex-1 flex-col gap-1 bg-card px-4 py-3 max-sm:last:odd:col-span-2">
          <dt className="text-xs text-muted-foreground">{d.nombre}</dt>
          <dd className="text-2xl leading-tight font-semibold">{d.valor}</dd>
          {d.detalle && <dd className="text-xs text-muted-foreground">{d.detalle}</dd>}
        </div>
      ))}
    </dl>
  );
}
