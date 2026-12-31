"use client";

import { useEffect, useState } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { pedir, type Trabajo, type VideoDisponible } from "./datos";
import { Desplegable } from "./desplegable";

export function Lanzar({
  alCerrar,
  alEmpezar,
}: {
  alCerrar: () => void;
  alEmpezar: (trabajo: Trabajo) => void;
}) {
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
    <Dialog open onOpenChange={(abierto) => !abierto && alCerrar()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Analizar un vídeo</DialogTitle>
          <DialogDescription>
            Tarda entre dos y cuatro veces lo que dura el vídeo, según su resolución. Los vehículos y
            las personas salen pixelados.
          </DialogDescription>
        </DialogHeader>
        <form
          id="lanzar"
          onSubmit={(e) => {
            e.preventDefault();
            void enviar();
          }}
        >
          {!videos && !error && <Skeleton className="h-28 w-full" />}
          {videos?.length === 0 && (
            <p>No hay vídeos. Copia uno en la carpeta «datos/videos» y vuelve a abrir esta ventana.</p>
          )}
          {elegido && (
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="video">Vídeo</FieldLabel>
                <Desplegable
                  id="video"
                  nombre="Vídeo"
                  className="w-full"
                  valor={video}
                  alCambiar={(v) => elegir(v, videos!)}
                  opciones={videos!.map((v) => ({ valor: v.nombre, texto: v.nombre }))}
                />
              </Field>
              {elegido.escenas.length ? (
                <Field>
                  <FieldLabel htmlFor="escena">Escena</FieldLabel>
                  <Desplegable
                    id="escena"
                    nombre="Escena"
                    className="w-full"
                    valor={escena}
                    alCambiar={setEscena}
                    opciones={elegido.escenas.map((n) => ({ valor: n, texto: n }))}
                  />
                  <FieldDescription>
                    Indica dónde están la calzada y la línea de conteo de esa cámara.
                  </FieldDescription>
                </Field>
              ) : (
                <Alert>
                  <AlertDescription>
                    Este vídeo no tiene escena. Márcala desde la terminal con{" "}
                    <code className="break-all">
                      uv run python -m radar escena &quot;datos/videos/{video}&quot;
                    </code>
                  </AlertDescription>
                </Alert>
              )}
            </FieldGroup>
          )}
        </form>
        {error && (
          <Alert variant="destructive">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}
        <DialogFooter>
          <DialogClose render={<Button variant="outline" />}>Cancelar</DialogClose>
          <Button type="submit" form="lanzar" disabled={!escena || enviando}>
            {enviando && <Spinner data-icon="inline-start" />}
            Analizar vídeo
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
