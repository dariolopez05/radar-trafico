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
  velocidad_kmh: number | null;
};

export type Detalle = { analisis: Analisis; cruces: Cruce[] };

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
  if (segundos < 90) return `${Math.round(segundos)} segundos`;
  const minutos = segundos / 60;
  return `${minutos.toLocaleString("es-ES", { maximumFractionDigits: 1 })} minutos`;
}

const PLURAL: Record<string, string> = {
  coche: "coches",
  camión: "camiones",
  autobús: "autobuses",
  moto: "motos",
  bicicleta: "bicicletas",
};

export const cantidad = (n: number, tipo: string) =>
  `${n} ${n === 1 ? tipo : (PLURAL[tipo] ?? tipo)}`;

export function contar<T>(lista: T[], clave: (e: T) => string): [string, number][] {
  const cuenta = new Map<string, number>();
  for (const e of lista) cuenta.set(clave(e), (cuenta.get(clave(e)) ?? 0) + 1);
  return [...cuenta].sort((a, b) => b[1] - a[1]);
}

export const mayuscula = (texto: string) => texto.charAt(0).toUpperCase() + texto.slice(1);

export const archivo = (ruta: string) => ruta.split(/[\\/]/).pop() ?? ruta;
