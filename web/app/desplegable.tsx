"use client";

import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";

export function Desplegable({
  id,
  nombre,
  valor,
  opciones,
  alCambiar,
  className,
}: {
  id?: string;
  nombre: string;
  valor: string;
  opciones: { valor: string; texto: string }[];
  alCambiar: (valor: string) => void;
  className?: string;
}) {
  return (
    <Select
      value={valor}
      items={opciones.map((o) => ({ value: o.valor, label: o.texto }))}
      onValueChange={(v) => alCambiar(v ?? "")}
    >
      <SelectTrigger id={id} aria-label={nombre} className={cn("bg-background", className)}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          {opciones.map((o) => (
            <SelectItem key={o.valor} value={o.valor}>
              {o.texto}
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  );
}
