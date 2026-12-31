"use client";

import { CctvIcon, SquareIcon, TriangleAlertIcon } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Spinner } from "@/components/ui/spinner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { AvisosActivos, HistorialAvisos } from "./avisos";
import {
  COLORES,
  decimal,
  kmh,
  mayuscula,
  mediana,
  pedir,
  reloj,
  SEPARACION_CORTA_S,
  type Camara,
  type Directo,
} from "./datos";
import { ComoSeCalcula } from "./explicacion";
import { Indicadores } from "./indicadores";

const ESTADOS: Record<Directo["estado"], string> = {
  conectando: "Conectando",
  en_directo: "En directo",
  reconectando: "Reconectando",
  parado: "Parado",
  error: "Cortado",
};

// Por debajo se pierden vehículos: lo medido está en PLAN.md, fase 7.
const RITMO_BAJO = 10;

const activo = (d: Directo | null) => d !== null && d.estado !== "parado" && d.estado !== "error";

export function VistaDirecto({
  camara,
  camaras,
  ocupado,
  alCambiarSesion,
}: {
  camara: Camara;
  camaras: Camara[];
  ocupado: boolean;
  alCambiarSesion: (camara: string | null) => void;
}) {
  const [sesionActual, setSesionActual] = useState<Directo | null>(null);
  const [sesion, setSesion] = useState(0);
  const [empezando, setEmpezando] = useState(false);
  const [parando, setParando] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    pedir<Directo | null>("/directo").then(
      (d) => {
        setSesionActual(d);
        setSesion(Date.now());
      },
      (e: Error) => setError(e.message),
    );
  }, []);

  const hayUna = activo(sesionActual);
  const abierta = hayUna ? sesionActual!.camara : null;
  useEffect(() => alCambiarSesion(abierta), [abierta, alCambiarSesion]);

  useEffect(() => {
    if (!hayUna) {
      setParando(false);
      return;
    }
    let pendiente = false;
    const reloj = setInterval(() => {
      // Si una respuesta tarda, no se piden más hasta que llegue.
      if (pendiente) return;
      pendiente = true;
      pedir<Directo | null>("/directo")
        .then(
          (d) => {
            setSesionActual(d);
            setError("");
          },
          (e: Error) => setError(e.message),
        )
        .finally(() => {
          pendiente = false;
        });
    }, 1000);
    return () => clearInterval(reloj);
  }, [hayUna]);

  const empezar = useCallback(async () => {
    setError("");
    setEmpezando(true);
    try {
      // Solo puede haber una: antes de abrir otra se espera a que la anterior suelte la GPU.
      if (activo(await pedir<Directo | null>("/directo"))) {
        await pedir("/directo", { method: "DELETE" });
        for (let i = 0; i < 40 && activo(await pedir<Directo | null>("/directo")); i++)
          await new Promise((seguir) => setTimeout(seguir, 500));
        await new Promise((seguir) => setTimeout(seguir, 500));
      }
      setSesionActual(
        await pedir<Directo>("/directo", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ camara: camara.id }),
        }),
      );
      setSesion(Date.now());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setEmpezando(false);
    }
  }, [camara.id]);

  function parar() {
    setParando(true);
    pedir("/directo", { method: "DELETE" }).catch((e: Error) => {
      setParando(false);
      setError(e.message);
    });
  }

  const directo = sesionActual?.camara === camara.id ? sesionActual : null;
  const enMarcha = activo(directo);
  const otra = hayUna && !directo ? camaras.find((c) => c.id === abierta)?.nombre : undefined;
  const total = Object.values(directo?.totales ?? {}).reduce((a, b) => a + b, 0);
  const lento = directo?.estado === "en_directo" && directo.segundos > 40 && directo.fps < RITMO_BAJO;

  return (
    <main className="flex flex-col gap-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="flex flex-wrap items-center gap-3 text-xl font-semibold">
            {camara.nombre}
            {directo && enMarcha && (
              <Badge variant={directo.estado === "en_directo" ? "destructive" : "secondary"}>
                {directo.estado === "en_directo" && (
                  <span className="size-1.5 rounded-full bg-current motion-safe:animate-pulse" />
                )}
                {ESTADOS[directo.estado]}
              </Badge>
            )}
          </h1>
          <p className="text-sm text-muted-foreground">
            Imágenes de {camara.autor}, licencia{" "}
            <a className="underline" href={camara.enlace} target="_blank" rel="noreferrer">
              {camara.licencia}
            </a>
            , modificadas.
          </p>
        </div>
        {enMarcha && (
          <Button variant="outline" onClick={parar} disabled={parando}>
            {parando ? <Spinner data-icon="inline-start" /> : <SquareIcon data-icon="inline-start" />}
            Parar el directo
          </Button>
        )}
      </header>

      {(error || directo?.error) && (
        <Alert variant="destructive">
          <TriangleAlertIcon />
          <AlertTitle>El directo no está disponible</AlertTitle>
          <AlertDescription>{error || directo?.error}</AlertDescription>
        </Alert>
      )}
      {camara.nota && (
        <Alert>
          <TriangleAlertIcon />
          <AlertDescription>{camara.nota}</AlertDescription>
        </Alert>
      )}
      <AvisosActivos avisos={directo?.avisos ?? []} />

      {!enMarcha && (
        <Empty className="border bg-card">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <CctvIcon />
            </EmptyMedia>
            <EmptyTitle>
              {directo ? `Directo terminado: ${total} vehículos` : "Esta cámara está parada"}
            </EmptyTitle>
            <EmptyDescription>
              {ocupado
                ? "Hay un análisis en marcha y los dos usan la tarjeta gráfica. Espera a que termine."
                : otra
                  ? `Ahora se analiza ${otra}. Al abrir esta, la otra se para.`
                  : "Se analiza según llega y no se guarda ninguna imagen. Se para solo al cerrar la página."}
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button onClick={() => void empezar()} disabled={ocupado || empezando}>
              {empezando ? <Spinner data-icon="inline-start" /> : <CctvIcon data-icon="inline-start" />}
              {directo ? "Volver a empezar" : "Ver en directo"}
            </Button>
          </EmptyContent>
        </Empty>
      )}

      {directo && (enMarcha || directo.vehiculos.length > 0) && (
        <>
          <Cifras directo={directo} total={total} />
          <section className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(380px,1fr)]">
            {enMarcha && (
              <figure className="overflow-hidden rounded-lg border bg-card">
                {directo.estado === "conectando" ? (
                  <div className="flex aspect-video flex-col items-center justify-center gap-3 bg-black text-sm text-white">
                    <Spinner className="size-6" />
                    Preparando el modelo y conectando con la cámara
                  </div>
                ) : (
                  // La sesión en la dirección evita que el navegador reutilice la emisión anterior.
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={`/api/directo/video?sesion=${sesion}`}
                    alt="Cámara en directo con los vehículos marcados"
                    className="max-h-[68vh] w-full bg-black object-contain"
                  />
                )}
                <figcaption className="px-4 py-2.5 text-xs text-muted-foreground">
                  Llega con menos de un minuto de retraso. De noche, con lluvia o con niebla el conteo
                  está menos comprobado.
                </figcaption>
              </figure>
            )}
            <Ultimos directo={directo} />
          </section>
          {lento && (
            <Alert>
              <TriangleAlertIcon />
              <AlertTitle>El ordenador no llega a todas las imágenes</AlertTitle>
              <AlertDescription>
                Se saltan algunas para no acumular retraso. Por debajo de 6 por segundo se escapan
                muchos vehículos. Cierra otros programas que usen la tarjeta gráfica.
              </AlertDescription>
            </Alert>
          )}
          <HistorialAvisos avisos={directo.avisos} vigilados={directo.vigilados} />
        </>
      )}
    </main>
  );
}

function Cifras({ directo, total }: { directo: Directo; total: number }) {
  const { totales, vehiculos, segundos, fps } = directo;
  const habitual = (sentido?: string) =>
    mediana(
      vehiculos.flatMap((v) =>
        (!sentido || v.sentido === sentido) && v.velocidad_kmh !== null ? [v.velocidad_kmh] : [],
      ),
    );
  const general = habitual();
  return (
    <Indicadores
      datos={[
        { nombre: "Vehículos", valor: total, detalle: `En ${reloj(segundos)}` },
        ...Object.keys(totales)
          .sort()
          .map((sentido, i) => {
            const suya = habitual(sentido);
            return {
              nombre: mayuscula(sentido),
              valor: (
                <span className="flex items-center gap-2">
                  <span className="size-2.5 rounded-[2px]" style={{ background: COLORES[i % COLORES.length] }} />
                  {totales[sentido]}
                </span>
              ),
              detalle: suya === null ? undefined : `Habitual: ${kmh(suya)}`,
            };
          }),
        ...(general === null
          ? []
          : [{ nombre: "Velocidad habitual", valor: kmh(general), detalle: "Estimada, sin validar" }]),
        { nombre: "Imágenes por segundo", valor: decimal(fps), detalle: "Lo ideal son 12,5" },
      ]}
    />
  );
}

function Ultimos({ directo }: { directo: Directo }) {
  const { vehiculos } = directo;
  const conCarril = vehiculos.some((v) => v.carril !== null);
  const conVelocidad = vehiculos.some((v) => v.velocidad_kmh !== null);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Últimos vehículos</CardTitle>
        <CardDescription>
          {conVelocidad
            ? "Velocidad estimada, sin validar."
            : directo.vigilados.length > 0
              ? "La velocidad aparece al cruzar el tramo medido."
              : "Cámara sin calibrar: se cuenta, pero no se mide la velocidad."}
        </CardDescription>
        {conVelocidad && (
          <CardAction>
            <ComoSeCalcula />
          </CardAction>
        )}
      </CardHeader>
      <CardContent>
        {vehiculos.length === 0 ? (
          <p className="text-muted-foreground">Aparecerán aquí cuando crucen la línea.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Hora</TableHead>
                <TableHead>Vehículo</TableHead>
                <TableHead>Sentido</TableHead>
                {conCarril && <TableHead className="text-right">Carril</TableHead>}
                {conVelocidad && <TableHead className="text-right">km/h</TableHead>}
                {conCarril && <TableHead className="text-right">Separación</TableHead>}
              </TableRow>
            </TableHeader>
            <TableBody>
              {vehiculos.slice(0, 11).map((v) => (
                <TableRow key={`${v.vehiculo}-${v.linea}-${v.hora}`}>
                  <TableCell className="text-muted-foreground">
                    {new Date(v.hora).toLocaleTimeString("es-ES")}
                  </TableCell>
                  <TableCell>
                    {mayuscula(v.tipo)} {v.vehiculo}
                  </TableCell>
                  <TableCell>{mayuscula(v.sentido)}</TableCell>
                  {conCarril && <TableCell className="text-right">{v.carril ?? "–"}</TableCell>}
                  {conVelocidad && (
                    <TableCell className="text-right font-semibold">
                      {v.velocidad_kmh === null ? "–" : Math.round(v.velocidad_kmh)}
                    </TableCell>
                  )}
                  {conCarril && (
                    <TableCell className="text-right">
                      {v.separacion_s === null ? (
                        "–"
                      ) : v.separacion_s < SEPARACION_CORTA_S ? (
                        <Badge variant="outline">{decimal(v.separacion_s)} s</Badge>
                      ) : (
                        `${decimal(v.separacion_s)} s`
                      )}
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
