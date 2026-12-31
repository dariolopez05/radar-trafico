"use client";

import { useEffect, useRef, useState } from "react";
import { pedir, type Trabajo, type VideoDisponible } from "./datos";

export function Lanzar({
  alCerrar,
  alEmpezar,
}: {
  alCerrar: () => void;
  alEmpezar: (trabajo: Trabajo) => void;
}) {
  const dialogo = useRef<HTMLDialogElement>(null);
  const [videos, setVideos] = useState<VideoDisponible[] | null>(null);
  const [video, setVideo] = useState("");
  const [escena, setEscena] = useState("");
  const [error, setError] = useState("");
  const [enviando, setEnviando] = useState(false);

  function elegir(nombre: string, lista: VideoDisponible[]) {
    setVideo(nombre);
    setEscena(lista.find((v) => v.nombre === nombre)?.escenas[0] ?? "");
  }

  useEffect(() => {
    dialogo.current?.showModal();
    pedir<VideoDisponible[]>("/videos").then(
      (lista) => {
        setVideos(lista);
        elegir((lista.find((v) => v.escenas.length) ?? lista[0])?.nombre ?? "", lista);
      },
      (e: Error) => setError(e.message),
    );
  }, []);

  const elegido = videos?.find((v) => v.nombre === video);

  async function enviar() {
    setEnviando(true);
    setError("");
    try {
      alEmpezar(
        await pedir<Trabajo>("/analisis", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ video, escena }),
        }),
      );
    } catch (e) {
      setError((e as Error).message);
      setEnviando(false);
    }
  }

  return (
    <dialog ref={dialogo} onClose={alCerrar} aria-labelledby="titulo-lanzar">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void enviar();
        }}
      >
        <h2 id="titulo-lanzar">Analizar un vídeo</h2>
        {!videos && !error && <p>Buscando vídeos…</p>}
        {videos?.length === 0 && (
          <p>No hay vídeos. Copia uno en la carpeta «datos/videos» y vuelve a abrir esta ventana.</p>
        )}
        {elegido && (
          <>
            <label>
              Vídeo
              <select value={video} onChange={(e) => elegir(e.target.value, videos!)}>
                {videos!.map((v) => (
                  <option key={v.nombre}>{v.nombre}</option>
                ))}
              </select>
            </label>
            {elegido.escenas.length ? (
              <label>
                Escena
                <select value={escena} onChange={(e) => setEscena(e.target.value)}>
                  {elegido.escenas.map((n) => (
                    <option key={n}>{n}</option>
                  ))}
                </select>
                <small>Indica dónde están la calzada y la línea de conteo de esa cámara.</small>
              </label>
            ) : (
              <p className="alerta">
                Este vídeo no tiene escena. Márcala desde la terminal con{" "}
                <code>uv run python -m radar escena datos/videos/{video}</code>
              </p>
            )}
            <p className="nota">
              Tarda entre dos y cuatro veces lo que dura el vídeo, según su resolución. Los vehículos y
              las personas salen pixelados.
            </p>
          </>
        )}
        {error && (
          <p className="alerta" role="alert">
            {error}
          </p>
        )}
        <div className="acciones">
          <button type="button" className="boton secundario" onClick={() => dialogo.current?.close()}>
            Cancelar
          </button>
          <button className="boton" disabled={!escena || enviando}>
            Analizar vídeo
          </button>
        </div>
      </form>
    </dialog>
  );
}
