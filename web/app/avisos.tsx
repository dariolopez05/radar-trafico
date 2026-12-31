import { TriangleAlertIcon } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { duracion, mayuscula, type Aviso } from "./datos";

const TITULOS: Record<Aviso["tipo"], string> = {
  parado: "Vehículo parado",
  sentido_contrario: "Vehículo en sentido contrario",
  arcen: "Vehículo circulando por el arcén",
  atasco: "Atasco",
};

const VIGILADOS: Record<Aviso["tipo"], string> = {
  parado: "vehículos parados más de 5 segundos",
  sentido_contrario: "vehículos en sentido contrario",
  arcen: "vehículos por el arcén",
  atasco: "atascos",
};

const lista = new Intl.ListFormat("es-ES", { type: "conjunction" });
const hora = (aviso: Aviso) => new Date(aviso.hora).toLocaleTimeString("es-ES");

function lugar(aviso: Aviso) {
  // En sentido contrario, el sentido es el del carril y no el del vehículo.
  const calzada = aviso.sentido && `calzada que ${aviso.sentido}`;
  const via = aviso.en_arcen ? "arcén" : aviso.carril && `carril ${aviso.carril}`;
  return [via, calzada].filter(Boolean).join(", ");
}

const quien = (aviso: Aviso) =>
  aviso.clase === null ? "Tráfico lento" : `${mayuscula(aviso.clase)} ${aviso.vehiculo}`;

/** Lo que está ocurriendo ahora. El contenedor siempre existe para que se lea en voz alta. */
export function AvisosActivos({ avisos }: { avisos: Aviso[] }) {
  return (
    <div role="alert" className="flex flex-col gap-3 empty:hidden">
      {avisos
        .filter((a) => a.activo)
        .map((a) => (
          <Alert key={a.numero} variant="destructive" role="presentation">
            <TriangleAlertIcon />
            <AlertTitle>{TITULOS[a.tipo]}</AlertTitle>
            <AlertDescription>
              {[quien(a), lugar(a)].filter(Boolean).join(", ")}. Desde las {hora(a)}.
            </AlertDescription>
          </Alert>
        ))}
    </div>
  );
}

export function HistorialAvisos({
  avisos,
  vigilados,
}: {
  avisos: Aviso[];
  vigilados: Aviso["tipo"][];
}) {
  if (vigilados.length === 0) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Avisos</CardTitle>
        <CardDescription>
          Se buscan {lista.format(vigilados.map((v) => VIGILADOS[v]))}, solo en el tramo medido.
          Probados con recorridos inventados, no con incidentes reales: no sirven para emergencias.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {avisos.length === 0 ? (
          <p className="text-muted-foreground">Ninguno desde que empezó el directo.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Hora</TableHead>
                <TableHead>Aviso</TableHead>
                <TableHead>Vehículo</TableHead>
                <TableHead>Lugar</TableHead>
                <TableHead className="text-right">Duración</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {avisos.slice(0, 10).map((a) => (
                <TableRow key={a.numero}>
                  <TableCell>{hora(a)}</TableCell>
                  <TableCell className="font-semibold">{TITULOS[a.tipo]}</TableCell>
                  <TableCell>{quien(a)}</TableCell>
                  <TableCell>{mayuscula(lugar(a))}</TableCell>
                  <TableCell className="text-right">
                    {a.activo ? (
                      <Badge variant="destructive">Ahora</Badge>
                    ) : (
                      duracion(Math.max(1, a.segundos))
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
