"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import { TriangleAlertIcon } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { Progress, ProgressLabel, ProgressValue } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { Barra, direccion, type Destino } from "./barra";
import { pedir, type Analisis, type Camara, type Detalle, type Directo, type Trabajo } from "./datos";
import { VistaDetalle } from "./detalle";
import { VistaDirecto } from "./directo";
import { Lanzar } from "./lanzar";

const parametros = () => new URLSearchParams(location.search);

/** Lo que pide la dirección. `?directo` sin nombre abre la primera cámara. */
function destinoEnDireccion(camaras: Camara[]): Destino | null {
  const p = parametros();
  if (p.has("directo")) {
    const id = p.get("directo") || camaras[0]?.id;
    return id ? { vista: "directo", id } : null;
  }
  const id = Number(p.get("analisis"));
  return id ? { vista: "videos", id } : null;
}

export default function Panel() {
  const [destino, setDestino] = useState<Destino | null>(null);
  const [lista, setLista] = useState<Analisis[] | null>(null);
  const [camaras, setCamaras] = useState<Camara[]>([]);
  const [enDirecto, setEnDirecto] = useState<string | null>(null);
  const [detalle, setDetalle] = useState<Detalle | null>(null);
  const [trabajo, setTrabajo] = useState<Trabajo | null>(null);
  const [lanzando, setLanzando] = useState(false);
  const [error, setError] = useState("");
  // Aparte del anterior, que se borra con cada consulta que sale bien.
  const [errorDetalle, setErrorDetalle] = useState("");
  const elegido = destino?.vista === "videos" ? destino.id : null;

  const ir = useCallback((nuevo: Destino) => {
    history.pushState(null, "", direccion(nuevo));
    setDestino(nuevo);
    setError("");
    scrollTo(0, 0);
  }, []);
  const abrir = useCallback((id: number) => ir({ vista: "videos", id }), [ir]);

  const cargarLista = useCallback(async () => {
    const analisis = await pedir<Analisis[]>("/analisis");
    setLista(analisis);
    return analisis;
  }, []);

  useEffect(() => {
    const fallo = (e: Error) => setError(e.message);
    let conocidas: Camara[] = [];
    Promise.all([cargarLista(), pedir<Camara[]>("/camaras")]).then(([analisis, todas]) => {
      conocidas = todas;
      setCamaras(todas);
      const inicial =
        destinoEnDireccion(todas) ??
        (analisis[0] ? ({ vista: "videos", id: analisis[0].id } as const) : null);
      // Se anota en la dirección para que «atrás» sepa a dónde volver.
      if (inicial) history.replaceState(null, "", direccion(inicial));
      setDestino(inicial);
    }, fallo);
    pedir<Directo | null>("/directo").then(
      (d) => d && d.estado !== "parado" && d.estado !== "error" && setEnDirecto(d.camara),
      fallo,
    );
    // Si se recarga la página a mitad de un análisis, se recupera su progreso.
    pedir<Trabajo | null>("/trabajo").then((t) => t?.estado === "en_marcha" && setTrabajo(t), fallo);
    const volver = () => setDestino((previo) => destinoEnDireccion(conocidas) ?? previo);
    addEventListener("popstate", volver);
    return () => removeEventListener("popstate", volver);
  }, [cargarLista]);

  useEffect(() => {
    setErrorDetalle("");
    if (elegido === null) return;
    let vigente = true;
    pedir<Detalle>(`/analisis/${elegido}`).then(
      (d) => {
        if (vigente) setDetalle(d);
      },
      (e: Error) => {
        if (!vigente) return;
        setDetalle(null);
        setErrorDetalle(e.message);
      },
    );
    return () => {
      vigente = false;
    };
  }, [elegido]);

  // Fuera de la vista del directo nadie más se entera de que se ha parado solo.
  const vigilar = enDirecto !== null && destino?.vista !== "directo";
  useEffect(() => {
    if (!vigilar) return;
    const reloj = setInterval(() => {
      pedir<Directo | null>("/directo?visita=false").then(
        (d) => setEnDirecto(d && d.estado !== "parado" && d.estado !== "error" ? d.camara : null),
        () => undefined, // Un fallo suelto no dice que se haya parado: se vuelve a preguntar.
      );
    }, 5000);
    return () => clearInterval(reloj);
  }, [vigilar]);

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

  const camara = destino?.vista === "directo" ? camaras.find((c) => c.id === destino.id) : null;
  return (
    <div className="flex min-h-dvh flex-col lg:flex-row">
      <Barra
        analisis={lista ?? []}
        camaras={camaras}
        actual={destino}
        enMarcha={enDirecto}
        ocupado={enMarcha}
        alIr={ir}
        alAnalizar={() => setLanzando(true)}
      />
      <div className="mx-auto flex w-full max-w-[1560px] min-w-0 flex-1 flex-col gap-4 p-4 pb-12 lg:px-6 lg:py-5">
        {trabajo && <Progreso trabajo={trabajo} alCerrar={() => setTrabajo(null)} />}
        {(error || errorDetalle) && (
          <Alert variant="destructive">
            <TriangleAlertIcon />
            <AlertDescription>{error || errorDetalle}</AlertDescription>
          </Alert>
        )}
        {camara ? (
          <VistaDirecto
            key={camara.id}
            camara={camara}
            camaras={camaras}
            ocupado={enMarcha}
            alCambiarSesion={setEnDirecto}
          />
        ) : destino?.vista === "directo" ? (
          <Vacio titulo="No existe esa cámara">Elige otra en la lista.</Vacio>
        ) : detalle && detalle.analisis.id === elegido ? (
          <VistaDetalle key={detalle.analisis.id} {...detalle} camaras={camaras} />
        ) : lista?.length === 0 ? (
          <Vacio titulo="Todavía no hay análisis">
            Pulsa «Analizar vídeo» para contar los vehículos de una grabación, o abre una cámara en
            directo.
          </Vacio>
        ) : (
          !error && !errorDetalle && <Skeleton className="h-96 w-full" />
        )}
      </div>
      {lanzando && (
        <Lanzar
          alCerrar={() => setLanzando(false)}
          alEmpezar={(t) => {
            setTrabajo(t);
            setLanzando(false);
          }}
        />
      )}
    </div>
  );
}

function Vacio({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <Empty className="border bg-card">
      <EmptyHeader>
        <EmptyTitle>{titulo}</EmptyTitle>
        <EmptyDescription>{children}</EmptyDescription>
      </EmptyHeader>
    </Empty>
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
      <Alert variant={estado === "error" ? "destructive" : "default"}>
        <AlertDescription className="flex flex-wrap items-center gap-3">
          {estado === "cancelado"
            ? `Análisis de ${video} cancelado. No se ha guardado nada.`
            : `El análisis de ${video} ha fallado: ${trabajo.error}`}
          <Button variant="outline" size="sm" onClick={alCerrar}>
            Cerrar
          </Button>
        </AlertDescription>
      </Alert>
    );
  }
  const parte = total && fotogramas ? Math.min(100, (fotogramas / total) * 100) : null;
  return (
    <div className="flex flex-wrap items-center gap-4 rounded-lg border bg-card p-4">
      <Progress value={parte} className="min-w-52 flex-1">
        <ProgressLabel>
          {fotogramas === 0 ? `Preparando el análisis de ${video}` : `Analizando ${video}`}
        </ProgressLabel>
        {parte !== null && <ProgressValue>{() => `${Math.floor(parte)} %`}</ProgressValue>}
      </Progress>
      <Button
        variant="outline"
        disabled={parando}
        onClick={() => {
          setParando(true);
          pedir("/trabajo", { method: "DELETE" }).catch(() => setParando(false));
        }}
      >
        {parando ? "Cancelando…" : "Cancelar análisis"}
      </Button>
    </div>
  );
}
