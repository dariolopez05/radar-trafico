"use client";

import { useRef, useState } from "react";
import { Calzada, resumenTipos } from "./calzada";
import { Columnas, TablaDatos } from "./columnas";
import { archivo, duracion, kmh, mayuscula, mediana, reloj, velocidades, type Detalle } from "./datos";

const COLORES = ["var(--azul)", "var(--naranja)", "#5b6670"];
const TRAMO_KMH = 5;

export function VistaDetalle({ analisis, cruces: todos }: Detalle) {
  const lineas = [...new Set(todos.map((c) => c.linea))];
  const [linea, setLinea] = useState(lineas[0]);
  const [instante, setInstante] = useState<number | null>(null);
  const [videoRoto, setVideoRoto] = useState(false);
  const video = useRef<HTMLVideoElement>(null);

  // Un vehículo puede cruzar varias líneas: sumarlas lo contaría más de una vez.
  const cruces = todos.filter((c) => c.linea === linea);
  const segundos = analisis.fotogramas / analisis.fps;
  const sentidos = [...new Set(cruces.map((c) => c.sentido))].sort();
  const sinCarriles = cruces.every((c) => c.carril === null);
  const conVideo = analisis.salida !== null && !videoRoto;

  function saltar(segundo: number) {
    if (!video.current) return;
    // Un segundo antes, para verlo llegar a la línea.
    video.current.currentTime = Math.max(0, segundo - 1);
    video.current.scrollIntoView({ block: "nearest" });
    void video.current.play().catch(() => undefined);
  }

  const paso = segundos >= 120 ? 60 : 10;
  // El margen evita un tramo vacío al final: los FPS reales no son exactos (24,99997).
  const intervalos = Array.from({ length: Math.max(1, Math.ceil(segundos / paso - 0.01)) }, (_, i) => i);
  const porTiempo = sentidos.map((nombre, i) => ({
    nombre,
    color: COLORES[i % COLORES.length]!,
    valores: intervalos.map(
      (n) =>
        cruces.filter(
          (c) =>
            c.sentido === nombre &&
            Math.min(intervalos.length - 1, Math.floor(c.segundo / paso)) === n,
        ).length,
    ),
  }));
  const detallesTiempo = intervalos.map(
    (n) => `De ${reloj(n * paso)} a ${reloj(Math.min(segundos, (n + 1) * paso))}`,
  );

  const medidas = velocidades(cruces);
  const desde = medidas.length ? Math.floor(Math.min(...medidas) / TRAMO_KMH) : 0;
  const hasta = medidas.length ? Math.floor(Math.max(...medidas) / TRAMO_KMH) : 0;
  const tramos = Array.from({ length: hasta - desde + 1 }, (_, i) => (desde + i) * TRAMO_KMH);
  const porVelocidad = sentidos.map((nombre, i) => {
    const suyas = velocidades(cruces.filter((c) => c.sentido === nombre));
    return {
      nombre,
      color: COLORES[i % COLORES.length]!,
      mediana: mediana(suyas),
      valores: tramos.map((t) => suyas.filter((v) => v >= t && v < t + TRAMO_KMH).length),
    };
  });
  const maximo = Math.max(...porVelocidad.flatMap((s) => s.valores), 1);
  const detallesVelocidad = tramos.map((t) => `${t} a ${t + TRAMO_KMH} km/h`);

  return (
    <main>
      <header className="titular">
        <h1>
          {cruces.length} vehículos en {duracion(segundos)}
        </h1>
        <p>
          {archivo(analisis.video)}, analizado el{" "}
          {new Date(analisis.fecha).toLocaleString("es-ES", { dateStyle: "long", timeStyle: "short" })}
        </p>
        {analisis.incompleto && (
          <p className="alerta">
            El vídeo se cortó antes del final: los datos cubren solo la parte que se pudo leer.
          </p>
        )}
        {lineas.length > 1 && (
          <label>
            Línea de conteo{" "}
            <select value={linea} onChange={(e) => setLinea(e.target.value)}>
              {lineas.map((l) => (
                <option key={l}>{l}</option>
              ))}
            </select>
          </label>
        )}
      </header>

      <section className="principal">
        {conVideo ? (
          <video
            ref={video}
            src={`/api/analisis/${analisis.id}/video`}
            controls
            muted
            playsInline
            preload="metadata"
            onTimeUpdate={(e) => setInstante(e.currentTarget.currentTime)}
            onError={() => setVideoRoto(true)}
          />
        ) : (
          <p className="sin-video">
            El vídeo de este análisis ya no está disponible. Los datos se conservan.
          </p>
        )}
        <div className="sentidos">
          {sentidos.map((nombre, i) => {
            const suyos = cruces.filter((c) => c.sentido === nombre);
            return (
              <div key={nombre} className="sentido">
                <h2>
                  <em style={{ background: COLORES[i % COLORES.length] }} />
                  {mayuscula(nombre)}
                </h2>
                <p className="cifra">{suyos.length}</p>
                <p>{resumenTipos(suyos)}</p>
                {medidas.length > 0 && (
                  <p>Velocidad habitual: {kmh(mediana(velocidades(suyos)))}</p>
                )}
              </div>
            );
          })}
          {medidas.length > 0 && <p className="nota">Velocidad estimada, sin validar.</p>}
        </div>
      </section>

      {cruces.length === 0 ? (
        <p>Ningún vehículo cruzó la línea de conteo en este vídeo.</p>
      ) : (
        <>
          <section>
            <h2>Quién pasó por cada {sinCarriles ? "sentido" : "carril"}</h2>
            <p>
              Cada trazo es un vehículo; los largos son camiones o autobuses.
              {conVideo && " Pulsa uno para verlo en el vídeo."}
            </p>
            {sinCarriles && (
              <p className="nota">
                Esta escena no permite separar los carriles: falta calibrarla o pasaron pocos
                vehículos.
              </p>
            )}
            <Calzada
              cruces={cruces}
              duracion={segundos}
              instante={conVideo ? instante : null}
              alElegir={conVideo ? saltar : null}
            />
          </section>

          <div className="graficas">
            <section>
              <h2>Vehículos {paso === 60 ? "por minuto" : "cada 10 segundos"}</h2>
              <ul className="leyenda">
                {porTiempo.map((s) => (
                  <li key={s.nombre}>
                    <em style={{ background: s.color }} />
                    {mayuscula(s.nombre)}
                  </li>
                ))}
              </ul>
              <Columnas
                etiquetas={intervalos.map((n) => reloj(n * paso))}
                detalles={detallesTiempo}
                series={porTiempo}
                cadaCuantas={Math.ceil(intervalos.length / 10)}
              />
              <TablaDatos primera="Tramo" detalles={detallesTiempo} series={porTiempo} />
            </section>

            <section>
              <h2>Reparto de velocidades</h2>
              {medidas.length ? (
                <>
                  <p className="nota">En km/h. Velocidad estimada, sin validar.</p>
                  {porVelocidad.map((s) => (
                    <figure key={s.nombre}>
                      <figcaption>
                        <em style={{ background: s.color }} />
                        {mayuscula(s.nombre)}, habitual {kmh(s.mediana)}
                      </figcaption>
                      <Columnas
                        etiquetas={tramos.map(String)}
                        detalles={detallesVelocidad}
                        series={[s]}
                        maximo={maximo}
                        cadaCuantas={Math.ceil(tramos.length / 8)}
                      />
                    </figure>
                  ))}
                  <TablaDatos primera="Velocidad" detalles={detallesVelocidad} series={porVelocidad} />
                </>
              ) : (
                <p>Esta escena no está calibrada, así que no hay velocidades.</p>
              )}
            </section>
          </div>

          <a className="boton" href={`/api/analisis/${analisis.id}/cruces.csv`} download>
            Descargar los datos en CSV
          </a>
        </>
      )}
    </main>
  );
}
