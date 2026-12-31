export type Analisis = {
  id: number;
  fecha: string;
  video: string;
  escena: string | null;
  fps: number;
  fotogramas: number;
  incompleto: boolean;
  salida: string | null;
  cruces: number;
};

export type Cruce = {
  segundo: number;
  vehiculo: number;
  tipo: string;
  linea: string;
  sentido: string;
  carril: number | null;
  carril_inicial: number | null;
  velocidad_kmh: number | null;
  velocidad_minima: number | null;
  velocidad_maxima: number | null;
  recorrido_m: number | null;
  aparece: number;
  desaparece: number;
  separacion_s: number | null;
  dudoso: boolean;
};

export type Punto = {
  segundo: number;
  x: number;
  y: number;
  distancia_m: number | null;
  velocidad_kmh: number | null;
};

export type Camara = {
  id: string;
  nombre: string;
  escena: string;
  nota: string;
  autor: string;
  licencia: string;
  enlace: string;
};

export type Aviso = {
  numero: number;
  tipo: "parado" | "sentido_contrario" | "arcen" | "atasco";
  vehiculo: number | null;
  clase: string | null;
  carril: number | null;
  en_arcen: boolean;
  sentido: string | null;
  hora: string;
  segundos: number;
  activo: boolean;
};

export type Directo = {
  camara: string;
  estado: "conectando" | "en_directo" | "reconectando" | "parado" | "error";
  error: string | null;
  segundos: number;
  fps: number;
  totales: Record<string, number>;
  vehiculos: {
    vehiculo: number;
    tipo: string;
    sentido: string;
    linea: string;
    hora: string;
    carril: number | null;
    velocidad_kmh: number | null;
    separacion_s: number | null;
  }[];
  avisos: Aviso[];
  vigilados: Aviso["tipo"][];
};

export type Detalle = { analisis: Analisis; cruces: Cruce[]; limite_kmh: number | null };

export type Trabajo = {
  video: string;
  estado: "en_marcha" | "terminado" | "cancelado" | "error";
  fotogramas: number;
  total: number | null;
  analisis: number | null;
  error: string | null;
};

export type VideoDisponible = {
  nombre: string;
  resolucion: [number, number];
  escenas: string[];
};

export async function pedir<T>(ruta: string, opciones?: RequestInit): Promise<T> {
  let respuesta: Response;
  try {
    respuesta = await fetch(`/api${ruta}`, opciones);
  } catch {
    throw new Error(
      "No hay conexión con el radar. Comprueba que «python -m radar servir» sigue abierto.",
    );
  }
  if (!respuesta.ok) {
    const cuerpo = await respuesta.json().catch(() => null);
    const detalle = cuerpo?.detail;
    throw new Error(typeof detalle === "string" ? detalle : `Error ${respuesta.status} del radar`);
  }
  return respuesta.json();
}

export function mediana(valores: number[]): number | null {
  if (!valores.length) return null;
  const orden = [...valores].sort((a, b) => a - b);
  const medio = Math.floor(orden.length / 2);
  return orden.length % 2 ? orden[medio]! : (orden[medio - 1]! + orden[medio]!) / 2;
}

export const velocidades = (cruces: Cruce[]) =>
  cruces.flatMap((c) => (c.velocidad_kmh === null ? [] : [c.velocidad_kmh]));

export const kmh = (valor: number | null) =>
  valor === null ? "sin velocidad" : `${Math.round(valor)} km/h`;

export function reloj(segundos: number): string {
  const total = Math.max(0, Math.floor(segundos));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

export function duracion(segundos: number): string {
  if (segundos < 90) return `${Math.round(segundos)} segundo${Math.round(segundos) === 1 ? "" : "s"}`;
  const minutos = segundos / 60;
  return `${minutos.toLocaleString("es-ES", { maximumFractionDigits: 1 })} minutos`;
}

const PLURAL: Record<string, string> = {
  coche: "coches",
  camión: "camiones",
  autobús: "autobuses",
  moto: "motos",
  bicicleta: "bicicletas",
  vehículo: "vehículos",
};

export const plural = (tipo: string) => PLURAL[tipo] ?? tipo;

export const cantidad = (n: number, tipo: string) => `${n} ${n === 1 ? tipo : plural(tipo)}`;

export function contar<T>(lista: T[], clave: (e: T) => string): [string, number][] {
  const cuenta = new Map<string, number>();
  for (const e of lista) cuenta.set(clave(e), (cuenta.get(clave(e)) ?? 0) + 1);
  return [...cuenta].sort((a, b) => b[1] - a[1]);
}

export const mayuscula = (texto: string) => texto.charAt(0).toUpperCase() + texto.slice(1);

export const archivo = (ruta: string) => ruta.split(/[\\/]/).pop() ?? ruta;

// Por debajo de dos segundos no suele dar tiempo a reaccionar si el de delante frena.
export const SEPARACION_CORTA_S = 2;

export const decimal = (valor: number, cifras = 1) =>
  valor.toLocaleString("es-ES", { minimumFractionDigits: cifras, maximumFractionDigits: cifras });

/** El mismo color para cada sentido en todo el panel. */
export const COLORES = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)"];

export const LARGOS = new Set(["camión", "autobús"]);

/** El valor que no superan `parte` de cada uno (0,85 = 85 de cada 100). */
export function percentil(valores: number[], parte: number): number | null {
  if (valores.length === 0) return null;
  const orden = [...valores].sort((a, b) => a - b);
  const lugar = (orden.length - 1) * parte;
  const abajo = Math.floor(lugar);
  const siguiente = orden[Math.min(abajo + 1, orden.length - 1)]!;
  return orden[abajo]! + (siguiente - orden[abajo]!) * (lugar - abajo);
}

/** Metros hasta el vehículo anterior del mismo carril, a la velocidad del que va detrás. */
export const distanciaAlDelante = (c: Cruce) =>
  c.separacion_s === null || c.velocidad_kmh === null || c.dudoso
    ? null
    : (c.separacion_s * c.velocidad_kmh) / 3.6;

/** El nombre de la cámara que grabó el vídeo o, si no es de ninguna conocida, el del archivo. */
export function nombreLugar(analisis: Analisis, camaras: Camara[]): string {
  const sinExtension = (ruta: string) => archivo(ruta).replace(/\.[^.]+$/, "");
  const escena = analisis.escena && sinExtension(analisis.escena);
  return (
    camaras.find((c) => c.escena === escena)?.nombre ??
    mayuscula(sinExtension(analisis.video).replaceAll("_", " "))
  );
}

export const entero = (valor: number) =>
  Math.round(valor).toLocaleString("es-ES", { useGrouping: "always" });
