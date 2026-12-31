# Radar de tráfico

Analiza vídeos de tráfico grabados con cámara fija: sigue cada vehículo, los cuenta por sentido y tipo, estima su velocidad y muestra los resultados en un panel web local. Funciona en un ordenador propio, sin enviar vídeos a ningún servicio. No lee matrículas ni reconoce personas, y pixela por defecto las zonas donde podrían verse.

![Vídeo analizado](docs/analizado.jpg)

![Panel web con la ficha de un vehículo](docs/panel.jpg)

## Cómo funciona

1. **Detectar:** RF-DETR-Seg marca la silueta de cada vehículo.
2. **Seguir:** ByteTrack mantiene su número de un fotograma a otro.
3. **Contar:** suma un vehículo cuando su apoyo en la calzada cruza una línea.
4. **Medir:** una calibración convierte píxeles en metros y una recta ajustada al último segundo da los km/h.
5. **Mostrar y guardar:** vídeo horizontal y vertical, base de datos SQLite, API y panel web. Al pulsar un vehículo en el vídeo se abre su ficha: velocidad a lo largo del tramo, carril y distancia con el de delante. También resume el tráfico de cada carril: vehículos por hora y por km, velocidad que no supera el 85 %, cuántos pasan del límite y porcentaje de pesados. El directo avisa de vehículos parados, en sentido contrario o por el arcén, y de atascos; estos avisos solo se han probado con trayectorias inventadas. Los mapas de calor son opcionales.
6. **Directo:** la misma cadena analiza en tiempo real una cámara pública de la E6 en Oslo, sin guardar imágenes. Hay otras cinco cámaras noruegas sin calibrar: cuentan, pero no miden la velocidad, y su conteo no está comprobado.

## Resultados medidos

Vídeo de prueba: 5 minutos de la autopista E6 en Oslo, de día y con tráfico fluido.

| Qué | Resultado |
|---|---|
| Conteo | 305 frente a 302 contados a ojo; ninguno perdido y 3 de más |
| Conteo a 12,5 imágenes por segundo, el ritmo del directo | 304 frente a 305 a 25 |
| Conteo del directo de noche, 90 segundos con carretera seca | 94 de 94 contados a ojo |
| Velocidad mediana | 71 km/h al acercarse y 70 km/h al alejarse (límite: 80) |

## Límites

- **La velocidad es una estimación sin validar.** La escala sale de medidas oficiales de las marcas viales, no de una medición en el lugar. El margen orientativo es del 10 %.
- Un vehículo con remolque puede contar como dos o tres. Los 3 de más fueron eso.
- El tipo (coche, camión…) no se ha comprobado vehículo a vehículo.
- De noche solo se han comprobado 90 segundos. No se ha probado con lluvia, niebla ni atascos.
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

Las cámaras en directo se definen en [camaras.toml](camaras.toml). Añade solo las que permitan usar sus imágenes; cada una necesita su propia escena.

La documentación de la API está en `http://127.0.0.1:8000/docs`. Los vídeos se copian en `datos/videos`.

## Fuentes

Contains data under the Norwegian licence for Open Government data ([NLOD](https://data.norge.no/nlod/en/2.0)) distributed by [Statens vegvesen](https://dataut.vegvesen.no/en/dataset/webkamera). Las imágenes se han modificado. El resto de fuentes está en [FUENTES.md](FUENTES.md).
