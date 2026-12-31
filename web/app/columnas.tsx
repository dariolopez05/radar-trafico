"use client";

import { useState } from "react";

export type Serie = { nombre: string; color: string; valores: number[] };

/** Columnas apiladas. Cada una muestra su detalle al señalarla o al llegar con el teclado. */
export function Columnas({
  etiquetas,
  detalles,
  series,
  maximo,
  cadaCuantas = 1,
}: {
  etiquetas: string[];
  detalles: string[];
  series: Serie[];
  maximo?: number;
  cadaCuantas?: number;
}) {
  const [activa, setActiva] = useState<number | null>(null);
  const totales = etiquetas.map((_, i) => series.reduce((s, x) => s + x.valores[i]!, 0));
  const tope = Math.max(1, maximo ?? Math.max(...totales));
  return (
    <div className="columnas" onPointerLeave={() => setActiva(null)}>
      {etiquetas.map((etiqueta, i) => {
        const texto = series.map((s) => `${s.nombre} ${s.valores[i]}`).join(", ");
        return (
          <div
            key={detalles[i]}
            className="columna"
            tabIndex={0}
            role="img"
            aria-label={`${detalles[i]}: ${texto}`}
            onPointerEnter={() => setActiva(i)}
            onFocus={() => setActiva(i)}
            onBlur={() => setActiva(null)}
          >
            <div className="columna-zona">
              {etiquetas.length <= 12 && totales[i]! > 0 && <span className="columna-total">{totales[i]}</span>}
              {series.map((s) =>
                s.valores[i] ? (
                  <div
                    key={s.nombre}
                    className="tramo"
                    style={{ height: `${(s.valores[i]! / tope) * 86}%`, background: s.color }}
                  />
                ) : null,
              )}
            </div>
            <span className="columna-etiqueta">{i % cadaCuantas ? "" : etiqueta}</span>
            {activa === i && (
              <div
                className="aviso aviso-columna"
                data-lado={i > etiquetas.length / 2 ? "izquierda" : "derecha"}
              >
                {series.map((s) => (
                  <div key={s.nombre}>
                    <em style={{ background: s.color }} />
                    <strong>{s.valores[i]}</strong> {s.nombre}
                  </div>
                ))}
                {detalles[i]}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

export function TablaDatos({
  primera,
  detalles,
  series,
}: {
  primera: string;
  detalles: string[];
  series: Serie[];
}) {
  return (
    <details className="tabla">
      <summary>Ver los datos en una tabla</summary>
      <table>
        <thead>
          <tr>
            <th scope="col">{primera}</th>
            {series.map((s) => (
              <th scope="col" key={s.nombre}>
                {s.nombre}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {detalles.map((d, i) => (
            <tr key={d}>
              <th scope="row">{d}</th>
              {series.map((s) => (
                <td key={s.nombre}>{s.valores[i]}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
