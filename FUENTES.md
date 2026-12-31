# Origen de imágenes y vídeos

Los archivos están en `datos/`, que no se sube a git.

| Archivo | Origen | Autor | Licencia | Uso |
|---|---|---|---|---|
| `imagenes/autovia.jpg` | [Pexels 10995755](https://www.pexels.com/video/elevated-view-of-highway-with-traffic-10995755/) (miniatura) | greenwish _ | [Pexels](https://www.pexels.com/license/) | Prueba del modelo, fase 0 |
| `imagenes/atasco.jpg` | [Pexels 2252223](https://www.pexels.com/video/traffic-flow-in-the-highway-2252223/) (miniatura) | Ver enlace | [Pexels](https://www.pexels.com/license/) | Prueba del modelo, fase 0 |
| `imagenes/atasco_1080.jpg` | Ampliación de la anterior | Ver enlace | Pexels | Medir rendimiento, fase 0 |
| `videos/autovia.mp4` | [Pexels 4261446](https://www.pexels.com/video/a-double-lane-highway-for-road-travelers-4261446/), versión 1080p a 25 fps | Jozef Papp | [Pexels](https://www.pexels.com/license/) | Vídeo de desarrollo, fase 1 |
| `videos/e6_oslo.mp4` | Cámara en directo [E6 Sandstuveien](https://kamera.atlas.vegvesen.no/api/images/0329031_1) (`0329031_1`), 800x600 a 25 fps, 5 minutos grabados el 31 de diciembre de 2026 a las 13:09 | Statens vegvesen | [NLOD 2.0](https://data.norge.no/nlod/en/2.0) | Validar el conteo, fase 2 |

La misma cámara se analiza en directo desde el panel (`camaras.toml`), sin guardar imágenes. Se muestra sin pixelar, solo en el propio ordenador: no publiques capturas.

Al publicar algo hecho con esa cámara: «Contains data under the Norwegian licence for Open Government data (NLOD) distributed by Statens vegvesen», con enlace a la licencia y a la fuente, e indicando que se ha modificado.

## Cámaras públicas comprobadas

| Fuente | Condiciones | Conclusión |
|---|---|---|
| [Statens vegvesen](https://dataut.vegvesen.no/en/dataset/webkamera) (Noruega), vídeo en directo | [NLOD](https://data.norge.no/nlod/en/2.0): permite copiar, usar y distribuir citando la fuente e indicando los cambios. No cubre datos personales: mantener el pixelado | Apta. Candidata principal: E6 Sandstuveien, Oslo (cámara `0329031_1`) |
| [Caltrans](https://cwwp2.dot.ca.gov/vm/streamlist.htm) (California), vídeo en directo | [Condiciones de uso](https://dot.ca.gov/conditions-of-use), enlazadas desde la propia página de cámaras: contenido de dominio público salvo indicación contraria; se puede copiar y distribuir según permita la ley | Apta. Alternativa: I-80 en Antelope Road (Sacramento) |
| [Iowa DOT](https://www.arcgis.com/home/item.html?id=c4063f200a7b4da5826e2ac86c677cf5) | El conjunto de datos es CC0 e incluye los enlaces a vídeo; no aclara si cubre el propio vídeo | Reserva |
| DGT (España) | No se ha encontrado un permiso claro para grabar vídeo | No usar sin confirmarlo |
| National Highways (Reino Unido) | [Exige licencia](https://nationalhighways.co.uk/roads-and-travel/live-travel-updates/traffic-cameracctv-services/standard-terms-and-conditions/) | No usar |

Consultado el 31 de diciembre de 2026.

### Candidatas para grabar vídeos de prueba

Ninguna se ha grabado. Las noruegas llevan la licencia NLOD y las californianas, las condiciones de Caltrans.

| Cámara | Imagen | Para qué sirve |
|---|---|---|
| E6 Furuset, Oslo (`0329004_1`) | 1024x576 a 25 fps | Más carriles y tráfico denso. Ya funciona en directo |
| E6 Karlshus, Råde (`0129003_1`) | 1024x576 a 25 fps | Recta larga, buena para calibrar |
| E6 Ingedal, Sarpsborg (`3001013_1`) | 1024x576 a 25 fps | Recta larga, buena para calibrar |
| E39 Fidjane, Kristiansand (`1029002_1`) | 1024x576 a 25 fps | Vista cercana en curva |
| E39 Forus, Stavanger (`1129024_2`) | 800x450 a 25 fps | Solo de día: de noche no se detectan los vehículos |
| I-80 Green Valley Road, California | 720x480 a 30 fps | Lluvia y tráfico denso |
| I-880 The Alameda, California | 1280x720 a 20 fps | De día, más resolución |
| US-101 Balboa Boulevard, California | 1280x720 a 15 fps | Calzada mojada, vista de frente |

El servidor de Caltrans respondió 403 tras abrir varias cámaras a la vez y seguía así en el último intento del día. No hay que insistir ni sortear el bloqueo: probar otro día, de una en una.


## Datos usados para calibrar

| Dato | Fuente | Licencia |
|---|---|---|
| Farolas, límite de velocidad y anchos de la E6 | [NVDB, Statens vegvesen](https://nvdbapiles.atlas.vegvesen.no/) | [NLOD](https://data.norge.no/nlod/en/2.0) |
| Medidas de las marcas viales | [Especificación de datos n.º 99, SINTEF](https://tfprod1.sintef.no/datakatalog/eksport/produktspesifikasjon/99.pdf) | Solo consulta |
