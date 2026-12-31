"use client";

import { PauseIcon, PlayIcon } from "lucide-react";
import { useEffect, useState, type MouseEvent, type RefObject } from "react";
import { Button } from "@/components/ui/button";
import { Slider } from "@/components/ui/slider";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { pedir, reloj, type Punto } from "./datos";

const RITMOS = [
  { valor: "0.25", texto: "¼×", nombre: "Un cuarto de la velocidad" },
  { valor: "0.5", texto: "½×", nombre: "Mitad de la velocidad" },
  { valor: "1", texto: "1×", nombre: "Velocidad normal" },
];

/** El vídeo analizado, con el vehículo elegido marcado encima y otros que se eligen al pulsar. */
export function Reproductor({
  video,
  analisis,
  duracion,
  recorrido,
  instante,
  alAvanzar,
  alPulsar,
  alFallar,
}: {
  video: RefObject<HTMLVideoElement | null>;
  analisis: number;
  duracion: number;
  recorrido: Punto[] | null;
  instante: number;
  alAvanzar: (segundo: number) => void;
  alPulsar: (vehiculo: number) => boolean;
  alFallar: () => void;
}) {
  const [enMarcha, setEnMarcha] = useState(false);
  const [ritmo, setRitmo] = useState("1");
  const [medidas, setMedidas] = useState({ ancho: 0, alto: 0 });

  // El aviso del navegador llega solo unas cuatro veces por segundo: la marca iría a saltos.
  useEffect(() => {
    if (!enMarcha) return;
    let siguiente = 0;
    const avanzar = () => {
      if (video.current) alAvanzar(video.current.currentTime);
      siguiente = requestAnimationFrame(avanzar);
    };
    avanzar();
    return () => cancelAnimationFrame(siguiente);
  }, [enMarcha, video, alAvanzar]);

  function alternar() {
    if (!video.current) return;
    if (video.current.paused) void video.current.play().catch(() => undefined);
    else video.current.pause();
  }

  async function pulsar(e: MouseEvent<SVGSVGElement>) {
    const matriz = e.currentTarget.getScreenCTM();
    if (!matriz || !video.current) return;
    const { x, y } = new DOMPoint(e.clientX, e.clientY).matrixTransform(matriz.inverse());
    const presentes = await pedir<{ vehiculo: number; x: number; y: number }[]>(
      `/analisis/${analisis}/situacion?segundo=${video.current.currentTime}`,
    ).catch(() => []);
    // La posición guardada es donde apoyan las ruedas; la gente pulsa en el centro del coche.
    const distancia = (v: { x: number; y: number }) =>
      Math.hypot(v.x - x, v.y - medidas.alto * 0.03 - y);
    const cercanos = presentes
      .filter((v) => distancia(v) < medidas.ancho * 0.07)
      .sort((a, b) => distancia(a) - distancia(b));
    if (!cercanos.some((v) => alPulsar(v.vehiculo))) alternar();
  }

  return (
    <div className="overflow-hidden rounded-lg border bg-card">
      <div className="relative bg-black">
        <video
          ref={video}
          src={`/api/analisis/${analisis}/video`}
          className="block max-h-[64vh] w-full object-contain"
          muted
          playsInline
          preload="metadata"
          onLoadedMetadata={(e) =>
            setMedidas({ ancho: e.currentTarget.videoWidth, alto: e.currentTarget.videoHeight })
          }
          onPlay={() => setEnMarcha(true)}
          onPause={(e) => {
            setEnMarcha(false);
            alAvanzar(e.currentTarget.currentTime);
          }}
          onTimeUpdate={(e) => alAvanzar(e.currentTarget.currentTime)}
          onSeeked={(e) => alAvanzar(e.currentTarget.currentTime)}
          onError={alFallar}
        />
        {medidas.ancho > 0 && (
          <svg
            className="absolute inset-0 size-full cursor-pointer"
            // Encaja igual que el vídeo, así que las coordenadas son las de sus píxeles.
            viewBox={`0 0 ${medidas.ancho} ${medidas.alto}`}
            preserveAspectRatio="xMidYMid meet"
            aria-hidden
            onClick={(e) => void pulsar(e)}
          >
            <rect width={medidas.ancho} height={medidas.alto} fill="transparent" />
            {recorrido && <Marca recorrido={recorrido} instante={instante} ancho={medidas.ancho} />}
          </svg>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-3 px-3 py-2.5">
        <Button
          size="icon"
          onClick={alternar}
          aria-label={enMarcha ? "Pausar el vídeo" : "Reproducir el vídeo"}
        >
          {enMarcha ? <PauseIcon /> : <PlayIcon />}
        </Button>
        <span className="w-24 text-sm text-muted-foreground">
          {reloj(instante)} / {reloj(duracion)}
        </span>
        <Slider
          className="min-w-32 flex-1"
          aria-label="Momento del vídeo"
          min={0}
          max={duracion}
          step={0.1}
          value={[Math.min(instante, duracion)]}
          onValueChange={(v) => {
            const segundo = Array.isArray(v) ? v[0] : v;
            if (video.current && segundo !== undefined) video.current.currentTime = segundo;
            if (segundo !== undefined) alAvanzar(segundo);
          }}
        />
        <ToggleGroup
          variant="outline"
          spacing={0}
          aria-label="Velocidad de reproducción"
          value={[ritmo]}
          onValueChange={([nuevo]) => {
            if (!nuevo) return;
            setRitmo(nuevo);
            if (video.current) video.current.playbackRate = Number(nuevo);
          }}
        >
          {RITMOS.map((r) => (
            <ToggleGroupItem key={r.valor} value={r.valor} aria-label={r.nombre}>
              {r.texto}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>
    </div>
  );
}

function Marca({ recorrido, instante, ancho }: { recorrido: Punto[]; instante: number; ancho: number }) {
  const siguiente = recorrido.findIndex((p) => p.segundo >= instante - 0.02);
  const visible = siguiente >= 0 && instante >= recorrido[0]!.segundo - 0.05;
  const punto = visible ? recorrido[siguiente]! : null;
  const trazo = ancho / 320;
  return (
    <g fill="none" stroke="var(--senal)" strokeLinecap="round" strokeLinejoin="round">
      <polyline
        points={recorrido.map((p) => `${p.x},${p.y}`).join(" ")}
        strokeWidth={trazo}
        strokeOpacity={0.75}
      />
      {punto && (
        <ellipse
          cx={punto.x}
          cy={punto.y}
          rx={ancho * 0.045}
          ry={ancho * 0.018}
          strokeWidth={trazo * 1.6}
        />
      )}
    </g>
  );
}
