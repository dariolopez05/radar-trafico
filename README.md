# Radar de tráfico

Analiza vídeos de tráfico grabados con cámara fija: sigue cada vehículo, los cuenta por sentido y tipo, estima su velocidad y muestra los resultados en un panel web local. Funciona en un ordenador propio, sin enviar vídeos a ningún servicio. No lee matrículas ni reconoce personas, y pixela por defecto las zonas donde podrían verse.

![Vídeo analizado](docs/analizado.jpg)

![Panel web](docs/panel.jpg)

## Cómo funciona

1. **Detectar:** RF-DETR-Seg marca la silueta de cada vehículo.
2. **Seguir:** ByteTrack mantiene su número de un fotograma a otro.
3. **Contar:** suma un vehículo cuando su apoyo en la calzada cruza una línea.
4. **Medir:** una calibración convierte píxeles en metros y una recta ajustada al último segundo da los km/h.
5. **Mostrar y guardar:** vídeo horizontal y vertical, base de datos SQLite, API y panel web con el tráfico por carril, por minuto y por velocidad. Los mapas de calor son opcionales.

## Resultados medidos

Vídeo de prueba: 5 minutos de la autopista E6 en Oslo, de día y con tráfico fluido.

| Qué | Resultado |
|---|---|
| Conteo | 305 frente a 302 contados a ojo; ninguno perdido y 3 de más |
| Velocidad mediana | 71 km/h al acercarse y 70 km/h al alejarse (límite: 80) |

## Límites

- **La velocidad es una estimación sin validar.** La escala sale de medidas oficiales de las marcas viales, no de una medición en el lugar. El margen orientativo es del 10 %.
- Un vehículo con remolque puede contar como dos o tres. Los 3 de más fueron eso.
- El tipo (coche, camión…) no se ha comprobado vehículo a vehículo.
- No se ha probado de noche, con lluvia ni en atascos.
- La cámara tiene que estar fija.
- En los mapas de calor, el fondo de la imagen sale más intenso porque cada punto abarca más metros de calzada. Sirven para comparar carriles a la misma distancia, no lo cercano con lo lejano.

## Uso

Necesita Windows, una GPU NVIDIA, [uv](https://docs.astral.sh/uv/) y FFmpeg.

```powershell
uv sync
uv run python -m radar comprobar
uv run python -m radar escena video.mp4
uv run python -m radar analizar video.mp4 --escena escenas/video.toml --calor --vertical
uv run python -m radar consultar 1
```

`escena` abre una ventana para marcar la calzada y la línea. Para medir la velocidad hay que añadir a mano el bloque `[calibracion]`; [escenas/e6_oslo.toml](escenas/e6_oslo.toml) sirve de ejemplo.

### Panel web

Se compila una vez, con Node 24, y después lo sirve Python en `http://127.0.0.1:8000`. Solo se abre desde el propio ordenador.

```text
cd web
npm ci
npm run build
cd ..
uv run python -m radar servir
```

La documentación de la API está en `http://127.0.0.1:8000/docs`. Los vídeos se copian en `datos/videos`.

## Fuentes

Contains data under the Norwegian licence for Open Government data ([NLOD](https://data.norge.no/nlod/en/2.0)) distributed by [Statens vegvesen](https://dataut.vegvesen.no/en/dataset/webkamera). Las imágenes se han modificado. El resto de fuentes está en [FUENTES.md](FUENTES.md).
