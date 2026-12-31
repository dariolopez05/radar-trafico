"use client";

import { DownloadIcon, MousePointerClickIcon, TriangleAlertIcon } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Calzada } from "./calzada";
import {
  archivo,
  COLORES,
  contar,
  duracion,
  entero,
  kmh,
  LARGOS,
  mayuscula,
  mediana,
  nombreLugar,
  pedir,
  plural,
  velocidades,
  type Camara,
  type Cruce,
  type Detalle,
  type Punto,
} from "./datos";
import { Desplegable } from "./desplegable";
import { ComoSeCalcula, MARGEN } from "./explicacion";
import { Ficha } from "./ficha";
import { Graficas } from "./graficas";
import { Indicadores } from "./indicadores";
import { Reproductor } from "./reproductor";
import { Tabla } from "./tabla";
import { medir, Trafico } from "./trafico";

export function VistaDetalle({
  analisis,
  cruces: todos,
  limite_kmh,
  camaras,
}: Detalle & { camaras: Camara[] }) {
  const lineas = [...new Set(todos.map((c) => c.linea))];
  const [linea, setLinea] = useState(lineas[0] ?? "");
  const [elegido, setElegido] = useState<Cruce | null>(null);
  const [recorrido, setRecorrido] = useState<Punto[] | null>(null);
  const [instante, setInstante] = useState(0);
  const [videoRoto, setVideoRoto] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const arriba = useRef<HTMLElement>(null);
  const avanzar = useCallback((segundo: number) => setInstante(segundo), []);

  // Un vehículo puede cruzar varias líneas: sumarlas lo contaría más de una vez.
  const cruces = useMemo(() => todos.filter((c) => c.linea === linea), [todos, linea]);
  const segundos = analisis.fotogramas / analisis.fps;
  const sinCarriles = cruces.every((c) => c.carril === null);
  const conVideo = analisis.salida !== null && !videoRoto;

  const vehiculo = elegido?.vehiculo;
  useEffect(() => {
    setRecorrido(null);
    if (vehiculo === undefined) return;
    let vigente = true;
    pedir<Punto[]>(`/analisis/${analisis.id}/vehiculos/${vehiculo}`).then(
      (r) => vigente && setRecorrido(r),
      () => undefined, // La ficha se entiende sin el recorrido.
    );
    return () => {
      vigente = false;
    };
  }, [analisis.id, vehiculo]);

  const ver = useCallback((cruce: Cruce) => {
    if (!video.current) return;
    // Un segundo antes de la línea, para verlo llegar; nunca antes de que aparezca.
    video.current.currentTime = Math.max(cruce.aparece, cruce.segundo - 1);
    void video.current.play().catch(() => undefined);
  }, []);

  const elegir = useCallback(
    (cruce: Cruce) => {
      setElegido(cruce);
      ver(cruce);
      arriba.current?.scrollIntoView({ block: "nearest" });
    },
    [ver],
  );

  return (
    <main className="flex flex-col gap-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">{nombreLugar(analisis, camaras)}</h1>
          <p className="text-sm text-muted-foreground">
            {archivo(analisis.video)}, {duracion(segundos)}. Analizado el{" "}
            {new Date(analisis.fecha).toLocaleString("es-ES", {
              dateStyle: "long",
              timeStyle: "short",
            })}
            .
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {lineas.length > 1 && (
            <Desplegable
              nombre="Línea de conteo"
              valor={linea}
              opciones={lineas.map((l) => ({ valor: l, texto: `Línea: ${l}` }))}
              alCambiar={(l) => {
                setLinea(l);
                setElegido(null);
              }}
            />
          )}
          <Button
            variant="outline"
            nativeButton={false}
            render={<a href={`/api/analisis/${analisis.id}/cruces.csv`} download />}
          >
            <DownloadIcon data-icon="inline-start" />
            Descargar CSV
          </Button>
        </div>
      </header>
      {analisis.incompleto && (
        <Alert>
          <TriangleAlertIcon />
          <AlertTitle>El vídeo se cortó antes del final</AlertTitle>
          <AlertDescription>Los datos cubren solo la parte que se pudo leer.</AlertDescription>
        </Alert>
      )}

      {cruces.length > 0 && <Cifras cruces={cruces} segundos={segundos} limite={limite_kmh} />}

      <section
        ref={arriba}
        className="grid scroll-mt-4 items-start gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(360px,1fr)]"
      >
        {conVideo ? (
          <Reproductor
            video={video}
            analisis={analisis.id}
            duracion={segundos}
            recorrido={recorrido}
            instante={instante}
            alAvanzar={avanzar}
            alPulsar={(id) => {
              const cruce = cruces.find((c) => c.vehiculo === id);
              if (cruce) setElegido(cruce);
              return cruce !== undefined;
            }}
            alFallar={() => setVideoRoto(true)}
          />
        ) : (
          <Empty className="border bg-card">
            <EmptyHeader>
              <EmptyTitle>El vídeo ya no está disponible</EmptyTitle>
              <EmptyDescription>Los datos del análisis se conservan.</EmptyDescription>
            </EmptyHeader>
          </Empty>
        )}
        {elegido ? (
          <Ficha
            cruce={elegido}
            todos={cruces}
            recorrido={recorrido}
            alElegir={elegir}
            alVer={conVideo ? () => ver(elegido) : null}
            alCerrar={() => setElegido(null)}
          />
        ) : (
          <Resumen cruces={cruces} conVideo={conVideo} />
        )}
      </section>

      {cruces.length > 0 && (
        <Tabs defaultValue="vias" className="gap-3">
          <TabsList>
            <TabsTrigger value="vias" className="px-3">
              {sinCarriles ? "Sentidos" : "Carriles"}
            </TabsTrigger>
            <TabsTrigger value="vehiculos" className="px-3">
              Vehículos
            </TabsTrigger>
            <TabsTrigger value="graficas" className="px-3">
              Gráficas
            </TabsTrigger>
          </TabsList>
          <TabsContent value="vias" className="flex flex-col gap-4">
            <Card>
              <CardHeader>
                <CardTitle>Paso de vehículos</CardTitle>
                <CardDescription>
                  Cada trazo es un vehículo; los anchos son camiones o autobuses. Pulsa uno para ver su
                  ficha.
                  {sinCarriles &&
                    " No se separan los carriles porque falta calibrar la escena o pasaron pocos vehículos."}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Calzada
                  cruces={cruces}
                  duracion={segundos}
                  instante={conVideo ? instante : null}
                  elegido={elegido}
                  alElegir={elegir}
                />
              </CardContent>
            </Card>
            <Trafico cruces={cruces} segundos={segundos} limite={limite_kmh} />
          </TabsContent>
          <TabsContent value="vehiculos">
            <Tabla cruces={cruces} elegido={elegido} alElegir={elegir} />
          </TabsContent>
          <TabsContent value="graficas">
            <Graficas cruces={cruces} segundos={segundos} />
          </TabsContent>
        </Tabs>
      )}
    </main>
  );
}

function Cifras({
  cruces,
  segundos,
  limite,
}: {
  cruces: Cruce[];
  segundos: number;
  limite: number | null;
}) {
  const m = medir(cruces, segundos, limite);
  const habitual = mediana(velocidades(cruces));
  const pesados = cruces.filter((c) => LARGOS.has(c.tipo)).length;
  return (
    <Indicadores
      datos={[
        { nombre: "Vehículos", valor: entero(cruces.length), detalle: `En ${duracion(segundos)}` },
        { nombre: "Vehículos por hora", valor: entero(m.porHora), detalle: "A este mismo ritmo" },
        ...(habitual === null || m.v85 === null
          ? []
          : [
              { nombre: "Velocidad habitual", valor: kmh(habitual), detalle: "Estimada, sin validar" },
              { nombre: "El 85 % no supera", valor: kmh(m.v85), detalle: "Estimada, sin validar" },
            ]),
        ...(habitual === null || limite === null
          ? []
          : [
              {
                nombre: `Por encima de ${limite} km/h`,
                valor: m.sobreLimite,
                detalle: `${m.sobreMargen} superan ${Math.round(limite * (1 + MARGEN))}, contando el margen`,
              },
            ]),
        {
          nombre: "Camiones y autobuses",
          valor: pesados,
          detalle: `${entero(m.pesados * 100)} % del total`,
        },
      ]}
    />
  );
}

/** Los dos sentidos lado a lado: es la comparación que más se consulta. */
function Resumen({ cruces, conVideo }: { cruces: Cruce[]; conVideo: boolean }) {
  const sentidos = [...new Set(cruces.map((c) => c.sentido))].sort();
  const porSentido = sentidos.map((s) => cruces.filter((c) => c.sentido === s));
  const conVelocidad = velocidades(cruces).length > 0;
  const tipos = contar(cruces, (c) => c.tipo).map(([tipo]) => tipo);
  const extremo = (lista: Cruce[], elegir: (...v: number[]) => number) => {
    const v = velocidades(lista);
    return v.length ? kmh(elegir(...v)) : "–";
  };
  const filas: { nombre: string; valores: ReactNode[]; fuerte?: boolean }[] = [
    { nombre: "Vehículos", valores: porSentido.map((l) => l.length), fuerte: true },
    ...tipos.map((tipo) => ({
      nombre: mayuscula(plural(tipo)),
      valores: porSentido.map((l) => l.filter((c) => c.tipo === tipo).length),
    })),
    ...(conVelocidad
      ? [
          {
            nombre: "Velocidad habitual",
            valores: porSentido.map((l) => {
              const v = mediana(velocidades(l));
              return v === null ? "–" : kmh(v);
            }),
            fuerte: true,
          },
          { nombre: "El más rápido", valores: porSentido.map((l) => extremo(l, Math.max)) },
          { nombre: "El más lento", valores: porSentido.map((l) => extremo(l, Math.min)) },
        ]
      : []),
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle>Por sentido</CardTitle>
        <CardDescription>
          {cruces.length === 0
            ? "Ningún vehículo cruzó la línea de conteo en este vídeo."
            : conVelocidad
              ? "Velocidades estimadas, sin validar."
              : "Escena sin calibrar: se cuenta, pero no se mide la velocidad."}
        </CardDescription>
        {conVelocidad && (
          <CardAction>
            <ComoSeCalcula />
          </CardAction>
        )}
      </CardHeader>
      {cruces.length > 0 && (
        <CardContent className="flex flex-col gap-4">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>
                  <span className="sr-only">Dato</span>
                </TableHead>
                {sentidos.map((s, i) => (
                  <TableHead key={s} className="text-right">
                    <span className="inline-flex items-center gap-2">
                      <span
                        className="size-2.5 rounded-[2px]"
                        style={{ background: COLORES[i % COLORES.length] }}
                      />
                      {mayuscula(s)}
                    </span>
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {filas.map((f) => (
                <TableRow key={f.nombre} className={f.fuerte ? "font-semibold" : undefined}>
                  <TableCell>{f.nombre}</TableCell>
                  {f.valores.map((v, i) => (
                    <TableCell key={sentidos[i]} className="text-right">
                      {v}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {conVideo && (
            <p className="flex items-center gap-2 text-muted-foreground">
              <MousePointerClickIcon className="size-4 shrink-0" />
              Pulsa un vehículo en el vídeo para ver su ficha.
            </p>
          )}
        </CardContent>
      )}
    </Card>
  );
}
