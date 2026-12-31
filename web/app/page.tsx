"use client";

import { useCallback, useEffect, useState } from "react";
import { archivo, pedir, type Analisis, type Detalle, type Trabajo } from "./datos";
import { VistaDetalle } from "./detalle";
import { Lanzar } from "./lanzar";

const enDireccion = () => Number(new URLSearchParams(location.search).get("analisis")) || null;

export default function Panel() {
  const [lista, setLista] = useState<Analisis[] | null>(null);
  const [elegido, setElegido] = useState<number | null>(null);
  const [detalle, setDetalle] = useState<Detalle | null>(null);
  const [trabajo, setTrabajo] = useState<Trabajo | null>(null);
  const [lanzando, setLanzando] = useState(false);
  const [error, setError] = useState("");

  const abrir = useCallback((id: number) => {
    history.pushState(null, "", `?analisis=${id}`);
    setElegido(id);
  }, []);

  const cargarLista = useCallback(async () => {
    const analisis = await pedir<Analisis[]>("/analisis");
    setLista(analisis);
    return analisis;
  }, []);

  useEffect(() => {
    const fallo = (e: Error) => setError(e.message);
    cargarLista().then((a) => {
      const inicial = enDireccion() ?? a[0]?.id ?? null;
      // Se anota en la dirección para que «atrás» sepa a qué análisis volver.
      if (inicial) history.replaceState(null, "", `?analisis=${inicial}`);
      setElegido(inicial);
    }, fallo);
    // Si se recarga la página a mitad de un análisis, se recupera su progreso.
    pedir<Trabajo | null>("/trabajo").then((t) => t?.estado === "en_marcha" && setTrabajo(t), fallo);
    const volver = () => setElegido(enDireccion());
    addEventListener("popstate", volver);
    return () => removeEventListener("popstate", volver);
  }, [cargarLista]);

  useEffect(() => {
    if (elegido === null) return;
    let vigente = true;
    pedir<Detalle>(`/analisis/${elegido}`).then(
      (d) => {
        if (!vigente) return;
        setDetalle(d);
        setError("");
      },
      (e: Error) => {
        if (!vigente) return;
        setDetalle(null);
        setError(e.message);
      },
    );
    return () => {
      vigente = false;
    };
  }, [elegido]);

  const enMarcha = trabajo?.estado === "en_marcha";
  useEffect(() => {
    if (!enMarcha) return;
    const reloj = setInterval(async () => {
      try {
        const nuevo = await pedir<Trabajo | null>("/trabajo");
        // Sin trabajo, el programa se ha reiniciado y lo que hacía se ha perdido.
        setTrabajo(
          (previo) =>
            nuevo ??
            (previo && { ...previo, estado: "error", error: "El radar se cerró antes de terminar." }),
        );
        if (nuevo?.estado === "terminado" && nuevo.analisis) {
          await cargarLista();
          abrir(nuevo.analisis);
        }
        setError("");
      } catch (e) {
        setError((e as Error).message);
      }
    }, 1000);
    return () => clearInterval(reloj);
  }, [enMarcha, cargarLista, abrir]);

  return (
    <>
      <div className="barra">
        <span className="marca">Radar de tráfico</span>
        {!!lista?.length && (
          <select
            aria-label="Análisis"
            value={elegido ?? ""}
            onChange={(e) => abrir(Number(e.target.value))}
          >
            {lista.map((a) => (
              <option key={a.id} value={a.id}>
                {a.id}. {archivo(a.video)}, {new Date(a.fecha).toLocaleDateString("es-ES")}
              </option>
            ))}
          </select>
        )}
        <button className="boton claro" disabled={enMarcha} onClick={() => setLanzando(true)}>
          Analizar vídeo
        </button>
      </div>

      {trabajo && <Progreso trabajo={trabajo} alCerrar={() => setTrabajo(null)} />}
      {error && (
        <p className="alerta suelta" role="alert">
          {error}
        </p>
      )}
      {lista?.length === 0 && !error && (
        <main>
          <h1>Todavía no hay análisis</h1>
          <p>Pulsa «Analizar vídeo» para contar los vehículos de una grabación.</p>
        </main>
      )}
      {detalle && <VistaDetalle key={detalle.analisis.id} {...detalle} />}
      {lanzando && (
        <Lanzar
          alCerrar={() => setLanzando(false)}
          alEmpezar={(t) => {
            setTrabajo(t);
            setLanzando(false);
          }}
        />
      )}
    </>
  );
}

function Progreso({ trabajo, alCerrar }: { trabajo: Trabajo; alCerrar: () => void }) {
  const { estado, video, fotogramas, total } = trabajo;
  const [parando, setParando] = useState(false);
  // El aviso puede seguir abierto al lanzar otro análisis: ese también se debe poder cancelar.
  useEffect(() => {
    if (estado !== "en_marcha") setParando(false);
  }, [estado]);
  if (estado === "terminado") return null;
  if (estado !== "en_marcha") {
    return (
      <div className="progreso" role="status">
        <span>
          {estado === "cancelado"
            ? `Análisis de ${video} cancelado. No se ha guardado nada.`
            : `El análisis de ${video} ha fallado: ${trabajo.error}`}
        </span>
        <button className="boton secundario" onClick={alCerrar}>
          Cerrar
        </button>
      </div>
    );
  }
  const parte = total && fotogramas ? Math.min(1, fotogramas / total) : null;
  return (
    <div className="progreso">
      <span>
        {fotogramas === 0
          ? `Preparando el análisis de ${video}`
          : `Analizando ${video}${parte === null ? "" : `: ${Math.floor(parte * 100)} %`}`}
      </span>
      <progress aria-label="Progreso del análisis" max={1} value={parte ?? undefined} />
      <button
        className="boton secundario"
        disabled={parando}
        onClick={() => {
          setParando(true);
          pedir("/trabajo", { method: "DELETE" }).catch(() => setParando(false));
        }}
      >
        {parando ? "Cancelando…" : "Cancelar análisis"}
      </button>
    </div>
  );
}
