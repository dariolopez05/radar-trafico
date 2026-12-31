# Radar de tráfico con visión artificial: plan

**Estado:** fases 0 a 7 hechas. La velocidad sigue sin validar con un coche real.
**Fecha:** 31 de diciembre de 2026

## 1. Qué vamos a construir

Un programa que recibe un vídeo de una calle grabado con cámara fija y devuelve:

1. **Un vídeo** con cada vehículo coloreado, su número de seguimiento y su velocidad estimada.
2. **Datos**: cuántos vehículos pasan, de qué tipo, en qué sentido, cuándo y a qué velocidad.
3. **Un mapa de calor** con las zonas por las que más se circula.
4. **Un panel web** para consultar todo lo anterior. Llega al final: primero trabajamos solo con vídeo.

**Para qué:** aprender, enseñarlo en tu portfolio y publicarlo en redes.

El reel de referencia se queda en colorear los coches. Nosotros llegamos a ese punto en la fase 1 y después convertimos los píxeles en información.

### Fuera del alcance

- Leer matrículas o identificar a personas.
- Multar o dar velocidades con valor legal.
- Cámara en movimiento (dashcam). La medición de velocidad depende de que la cámara no se mueva.
- Detección de casi-choques. Es una ampliación posible (sección 10).

## 2. Cómo funciona, explicado paso a paso

Un vídeo es una serie de fotos (fotogramas), normalmente 25 o 30 por segundo. Cada una pasa por esta cadena:

```text
vídeo → detectar → seguir → contar ─┐
                      │             ├→ dibujar → vídeo final
                      ├→ medir ─────┤
                      └→ calor ─────┘
                             └→ guardar → SQLite → API → panel web
```

| Paso | Pregunta que responde | Cómo |
|---|---|---|
| **Detectar** | ¿Qué hay en esta foto y dónde? | Una red neuronal ya entrenada devuelve, para cada vehículo, su tipo, una caja, una máscara (su silueta exacta) y una confianza de 0 a 1 |
| **Seguir** | ¿Es el mismo coche que en la foto anterior? | Un algoritmo predice dónde debería estar cada coche y lo empareja con las nuevas detecciones. Así cada uno conserva su ID |
| **Contar** | ¿Ha cruzado la línea? | Dibujamos una línea virtual. Cuando un ID pasa de un lado al otro, suma uno |
| **Medir** | ¿A qué velocidad va? | Convertimos su posición de píxeles a metros y dividimos la distancia entre el tiempo |
| **Calor** | ¿Por dónde se circula más? | Acumulamos el punto donde cada coche toca el suelo |

### La idea más importante: pasar de píxeles a metros

En la imagen, un coche lejano se mueve pocos píxeles aunque vaya rápido, por la perspectiva. No basta con contar píxeles.

La solución se llama **homografía**. Marcamos en la imagen 4 puntos de la calzada que formen un rectángulo en la realidad e indicamos cuánto mide en metros. OpenCV calcula la transformación que convierte la imagen en una vista desde arriba. En esa vista, las distancias sí son reales.

```text
  Lo que ve la cámara           Vista desde arriba
        /‾‾‾\                      ┌─────┐
       /     \          →          │     │  30 m
      /       \                    │     │
     /_________\                   └─────┘
                                     7 m
```

Usamos el punto **inferior central** de la caja del coche, que es donde más o menos toca el suelo. La homografía solo es válida sobre el plano de la calzada: el techo del coche daría un resultado falso.

Ejemplo: si un coche avanza 10 m en 18 fotogramas de un vídeo a 25 fps, han pasado 0,72 s. 10 / 0,72 = 13,9 m/s, es decir, 50 km/h.

## 3. Tecnologías

### Visión artificial (fases 0 a 4)

| Tecnología | Versión | Licencia | Para qué | Por qué esta |
|---|---|---|---|---|
| Python | 3.12 | PSF | Lenguaje | Ya la tienes instalada y es compatible con todo lo demás |
| uv | 0.11.7 | MIT / Apache 2.0 | Entorno y dependencias | Ya instalado; fija versiones exactas |
| PyTorch | **2.11.0 + CUDA 12.8** | BSD y otras | Ejecutar la red en la GPU | Es la versión que he comprobado que funciona en tu equipo (sección 4) |
| RF-DETR-Seg (`rfdetr`) | 1.14.3 | Apache 2.0 | Detección y máscaras | Permite uso comercial sin abrir tu código |
| trackers | 2.7.2 | Apache 2.0 | Seguimiento (ByteTrack) | Se integra directamente con supervision |
| supervision | 0.34.4 | MIT | Líneas, zonas, dibujo | Evita programar a mano lo que ya está resuelto |
| OpenCV | 5.1.0 | Apache 2.0 | Vídeo, homografía | Estándar del sector |
| FFmpeg | Instalado | LGPL / GPL | Normalizar y exportar vídeo | Ya instalado |

**Por qué no YOLO, que es lo que usa el reel:** Ultralytics YOLO es AGPL-3.0. Si un día vendes el producto, tendrías que publicar tu código o pagar una licencia. RF-DETR-Seg evita esa duda desde el principio.

### Datos y web (fases 5 y 6)

| Tecnología | Para qué | Por qué esta |
|---|---|---|
| SQLite | Guardar resultados | Es un solo archivo y viene con Python. No hace falta un servidor |
| FastAPI | Entregar los datos a la web | Sencillo y genera su propia documentación |
| Next.js + TypeScript | Panel web | Ya tienes Node 24 y herramientas para ello |
| shadcn/ui + Tailwind | Controles, tarjetas, tablas y ventanas del panel | El código de cada pieza queda en el proyecto y se puede cambiar. Funciona con teclado y lector de pantalla |
| Recharts | Gráficas | Es la librería que usa shadcn/ui |

### Calidad

`pytest` para las pruebas y `ruff` para el estilo.

## 4. Tu equipo y el riesgo principal

| Componente | Lo que tienes | Valoración |
|---|---|---|
| GPU | RTX 3060, 12 GB | Suficiente |
| RAM | 16 GB | Suficiente leyendo el vídeo fotograma a fotograma |
| Disco | 28 GB libres en C:, 93 GB en D: | Justo en C: si guardas muchos vídeos |
| Cámara | No detectada | Trabajamos con archivos de vídeo |

### Smart App Control

Windows tiene activa una protección, **Smart App Control**, que bloquea archivos sin reputación conocida. En los registros de tu equipo aparecen bloqueos recientes de archivos de PyTorch.

He probado instalaciones que ya tenías y **PyTorch 2.11.0+cu128 ejecuta cálculos en la GPU**. Por eso usamos esa versión y no la última. En la fase 0 hemos comprobado que **todas las librerías cargan sin bloqueos**. La primera carga de PyTorch tardó 86 segundos.

Si algo queda bloqueado al actualizar, por este orden:

1. Probar otra versión de esa librería.
2. Ejecutar la parte de visión en Linux dentro de Windows (WSL2). Ya tienes WSL2 por Docker; habría que instalar una distribución.

No propongo desactivar la protección. Esa decisión sería tuya, y no hace falta para empezar.

### De dónde salen los vídeos

La idea es que el resultado final sea de Valencia. Esto es lo que he comprobado el 31 de diciembre de 2026:

| Fuente | ¿Sirve? | Motivo |
|---|---|---|
| Cámaras del Ayuntamiento de València | **No** | Emiten vídeo, pero el visor avisa de que está prohibido grabar, reproducir o difundir las imágenes. La que he probado va a 352 × 288 píxeles y la página corta la emisión a los 20 segundos |
| Cámaras de la DGT (autovías) | Sin confirmar | Su portal de datos no respondía. Hay que ver si dan vídeo o solo fotos sueltas: con fotos no se puede seguir un coche ni medir su velocidad |
| Bancos de vídeo gratuitos (Pexels y similares) | **Sí, para empezar** | Hay tráfico grabado desde puentes. No he encontrado ninguno de Valencia con cámara fija. Se revisa la licencia de cada clip |
| Grabación propia en Valencia | **Sí, la mejor** | Buena calidad, vídeo tuyo y podemos medir la calzada para calibrar |

El listado de cámaras municipales se publica como dato abierto (CC BY 4.0), pero esa licencia cubre el listado, no permite saltarse la prohibición sobre las imágenes.

**Decisión:** fases 0 a 2 con un clip gratuito; a partir de la fase 3, un vídeo grabado por ti en Valencia. Si no puedes grabarlo, seguimos con clips y la velocidad queda como demostración sin validar.

**Cómo grabarlo:** móvil en trípode, en un lugar peatonal permitido y elevado (una pasarela sobre una avenida o autovía), de día, en horizontal, 1080p, zoom fijo y 5 a 10 minutos sin mover el encuadre. Nunca desde el arcén ni desde la calzada.

**Extra para el portfolio:** el Ayuntamiento publica con licencia CC BY 4.0 la intensidad de tráfico medida por sensores en la calzada. Si grabamos en un tramo con sensor, podemos comparar nuestro conteo con el oficial. Antes habrá que comprobar que los datos cubren ese tramo y esa hora.

## 5. Estructura del proyecto

```text
vision_artificial/
├── README.md             Presentación del proyecto
├── PLAN.md               Este documento
├── AGENTS.md             Reglas para cualquier agente de IA
├── CLAUDE.md             Reglas específicas de Claude Code
├── FUENTES.md            Origen y licencia de cada imagen y vídeo
├── pyproject.toml        Dependencias
├── src/radar/
│   ├── entorno.py        Comprobar librerías y GPU
│   ├── imagenes.py       Leer y guardar imágenes
│   ├── rendimiento.py    Medir la velocidad de los modelos
│   ├── config.py         Leer y validar la configuración de cada escena
│   ├── video.py          Leer, normalizar y exportar vídeo
│   ├── detector.py       RF-DETR-Seg
│   ├── seguimiento.py    ByteTrack
│   ├── movimiento.py     Descarta lo que nunca se mueve
│   ├── editor.py         Marcar la escena con el ratón
│   ├── conteo.py         Zona de calzada y líneas virtuales
│   ├── calibracion.py    Píxeles → metros
│   ├── velocidad.py      Metros → km/h
│   ├── calor.py          Mapa de calor
│   ├── vertical.py       Encuadre 9:16 para redes
│   ├── privacidad.py     Pixelado
│   ├── dibujo.py         Máscaras, etiquetas y estelas
│   ├── almacen.py        SQLite
│   ├── pipeline.py       Une todos los pasos
│   ├── cli.py            Comandos
│   ├── carriles.py       Deduce los carriles
│   ├── trabajos.py       Análisis en segundo plano
│   ├── directo.py        Cámara pública en directo
│   └── api.py            FastAPI
├── tests/
├── docs/                 Imágenes del README
├── camaras.toml          Cámaras en directo permitidas, con su licencia
├── escenas/              Un TOML por cámara: líneas, 4 puntos, medidas
├── web/                  Next.js
└── datos/                Vídeos, modelos y resultados. Nunca va a git
```

Cada archivo resuelve un solo paso de la cadena. Así puedes leerlos por separado y cambiar, por ejemplo, el detector sin tocar el resto.

### Configuración de una escena

Cada cámara o encuadre tiene su archivo. Ejemplo orientativo:

```toml
nombre = "calle-ejemplo"
resolucion = [1280, 720]
zona = [[300, 200], [900, 200], [1280, 720], [0, 720]]

[[lineas]]
nombre = "principal"
inicio = [100, 600]
fin = [1180, 600]
sentidos = ["se aleja", "se acerca"]

[calibracion]
# Lejos izquierda, lejos derecha, cerca derecha y cerca izquierda.
puntos_imagen = [[480, 300], [800, 300], [1100, 680], [180, 680]]
ancho_m = 7.0
largo_m = 30.0
```

## 6. Fases

Cada fase termina en algo que puedes ver y probar. Antes de cada una te explico qué voy a hacer. Al acabar, te explico el código y esperamos a tu visto bueno para seguir.

### Fase 0. Preparar el terreno

**Objetivo:** comprobar que todo funciona en tu equipo antes de programar nada más.

- Crear el repositorio git, el entorno y las dependencias con versiones fijas.
- Comprobar que cada librería se carga con Smart App Control activo.
- Pasar una imagen por el modelo en la GPU.
- Descargar 2 o 3 clips gratuitos de tráfico con cámara fija, que elegirás tú. Anotar origen, autor y licencia.
- Medir los fotogramas por segundo de los modelos Nano, Small y Medium en tu GPU.

| Función | Qué hace |
|---|---|
| `comprobar_entorno()` | Informa de GPU, versiones y librerías bloqueadas |
| `medir_rendimiento(modelo, video)` | Devuelve FPS y memoria usada |

**Terminada cuando:** el modelo detecta coches en una imagen usando la GPU y hemos elegido tamaño de modelo con datos.

**Aprenderás:** qué es un entorno virtual, qué hace la GPU, qué es un modelo preentrenado.

**Resultado (31 de diciembre de 2026).** Medido con una imagen ampliada a 1920 × 1080, 100 repeticiones por modelo, incluyendo preparar la imagen y generar las máscaras:

| Modelo | FPS (rango entre pasadas) | Memoria de GPU |
|---|---|---|
| Nano | 20 a 25 | 256 MB |
| Small | 18 a 22 | 339 MB |
| **Medium (elegido)** | 19 a 23 | 451 MB |

Los rangos se solapan: con vídeo 1080p no hemos visto una diferencia fiable de velocidad entre los tres.

Elegimos Medium porque trabajamos con vídeos grabados y sus autores publican mejor precisión que en los otros dos. No hemos medido la precisión en nuestras escenas: con una sola imagen no se puede. Se revisará con el clip real.

### Fase 1. Igualar el reel

**Objetivo:** vídeo de entrada → vídeo con máscaras, IDs y estelas.

| Función | Qué hace |
|---|---|
| `normalizar_video(ruta)` | Pasa el vídeo a FPS constantes. Los móviles suelen grabar con FPS variables y eso falsearía la velocidad |
| `Detector.detectar(fotograma)` | Devuelve los vehículos y personas detectados |
| `Seguidor.actualizar(detecciones)` | Asigna un ID estable a cada vehículo |
| `Pixelador.aplicar(fotograma, detecciones)` | Oculta la cabeza de las personas, la mitad baja de los vehículos (matrícula) y a los ocupantes de los cercanos |
| `Dibujante.dibujar(fotograma, vehiculos)` | Pinta máscaras, etiquetas y estelas |
| `procesar_video(entrada, salida)` | Ejecuta la cadena completa |

Clases que usamos del modelo: persona (1), bicicleta (2), coche (3), moto (4), autobús (6) y camión (8). Las personas solo se detectan para pixelarlas; no se cuentan ni se guardan.

**Terminada cuando:** el vídeo exportado se reproduce bien, conserva el audio si lo pides y los ID se mantienen en la mayoría de los coches sin obstáculos.

**Aprenderás:** detección frente a segmentación, umbral de confianza, seguimiento.

**Resultado (31 de diciembre de 2026)**, con `datos/videos/autovia.mp4` (31 s, 766 fotogramas):

- El vídeo completo se procesa en unos 90 segundos.
- Todos los vehículos que recorren la parte cercana de la calzada conservan su ID hasta salir de la imagen.
- A lo lejos hay dos cortes: un coche rojo que va pegado a otro cambia de ID, y una furgoneta parece reaparecer con otro ID tras pasar por detrás de un poste. Alargar la memoria del seguidor de 1 a 2 segundos no lo arregló, así que se queda en 1.
- Un panel se etiquetaba como camión y una sombra como coche. `movimiento.py` descarta lo que nunca se mueve: de 41 ID se pasa a 36.
- Siguen apareciendo vehículos de otra carretera. En la fase 2 limitaremos el análisis a una zona de la calzada.

Decisiones que salieron de las pruebas:

- **Resolución de entrada 768.** El modelo encogía la imagen a 432 × 432 y fundía coches lejanos. Con 768 pasamos de 6,2 a 10,3 vehículos seguidos por fotograma en el tramo final del vídeo. La tabla de rendimiento de la fase 0 se midió con 432.
- **Ocupantes.** Ocultar solo la matrícula dejaba ver a las personas tras el parabrisas. En los vehículos de 80 píxeles o más de ancho se pixela el vehículo entero.
- **Solo lo que se mueve.** Un vehículo aparece cuando ha avanzado al menos un 10 % de su tamaño, y desde entonces no desaparece aunque se pare. A cambio tarda en aparecer (12 fotogramas de mediana, 54 como máximo en este vídeo), y uno ya parado al empezar no sale hasta que arranca.
- **Tipo por votación.** Cada vehículo muestra el tipo más votado, para que no cambie de coche a camión.

### Fase 2. Contar

**Objetivo:** saber cuántos vehículos pasan, por tipo y sentido.

| Función | Qué hace |
|---|---|
| `cargar_escena(ruta)` | Lee el TOML y avisa si algo está mal |
| `elegir_puntos(fotograma, nombre)` | Abre un fotograma para marcar la zona y la línea con el ratón |
| `ZonaCalzada.filtrar(vehiculos)` | Quita lo que está fuera de la calzada |
| `Contador.actualizar(vehiculos, fotograma)` | Detecta cruces y suma por tipo y sentido |

Decisiones:

- La zona de calzada (`zona`) se aplica después del seguimiento. Lo que apoya fuera no se muestra ni se cuenta, pero sí se pixela.
- Un cruce vale tras 3 fotogramas seguidos al otro lado, para que una caja que tiembla no cuente varias veces.
- Si un vehículo cruza antes de que sepamos que se mueve, el cruce queda pendiente y se suma al confirmarlo.
- La línea debe quedar lejos de donde aparecen los vehículos: hay que verlos a los dos lados.
- Se rechazan los contornos que se cruzan y las líneas que no pasan por la zona.
- La escena guarda la resolución. Con un vídeo de otro tamaño, el programa se detiene en vez de contar mal.

**Primera comprobación (31 de diciembre de 2026):** en `autovia.mp4` cruzan 11 vehículos. El programa cuenta los 11, con sentido y tipo correctos (7 se acercan, uno de ellos camión, y 4 se alejan). El conteo de referencia se hizo a ojo con un fotograma original por segundo.

**Validación (31 de diciembre de 2026):** `e6_oslo.mp4`, 5 minutos de una cámara pública de Oslo.

| Sentido | A ojo | Programa | Perdidos | De más |
|---|---|---|---|---|
| Se acerca | 156 | 157 | 0 | 1 |
| Se aleja | 146 | 148 | 0 | 2 |
| **Total** | **302** | **305** | **0** | **3 (1,0 %)** |

- El conteo de referencia se hizo antes de ver el resultado, con una imagen de barrido (los píxeles bajo la línea, fotograma a fotograma). Los cruces se emparejaron uno a uno por sentido y momento. Está en `datos/referencias/e6_oslo.json`.
- **Los 3 de más son remolques:** un coche con remolque contó como dos vehículos y un camión con remolque, como tres.
- El tipo no se ha validado vehículo a vehículo. El remolque del coche, por ejemplo, salió como camión.
- Son condiciones favorables: de día, tráfico fluido y cámara en alto. No sabemos cómo se comporta de noche ni en atascos.

Detalle técnico: por defecto, supervision exige que crucen las cuatro esquinas de la caja. Usaremos el punto inferior central, que representa mejor la posición en la calzada.

**Terminada cuando:** contamos a mano un vídeo con al menos 50 vehículos y el programa se equivoca en un 5 % o menos. Si no llega, analizamos los fallos antes de seguir.

**Aprenderás:** por qué contar detecciones no es contar coches, y cómo se valida un sistema de este tipo.

### Fase 3. Medir velocidad

**Objetivo:** km/h estimados para cada vehículo.

| Función | Qué hace |
|---|---|
| `Calibrador.a_metros(puntos)` | Aplica la homografía |
| `Calibrador.vista_cenital(fotograma)` | Genera la imagen desde arriba para revisar la calibración a ojo |
| `EstimadorVelocidad.actualizar(id, punto, fotograma)` | Guarda posiciones y calcula la velocidad |
| `EstimadorVelocidad.medianas()` | Da una sola velocidad por vehículo |

Decisiones:

- Usamos el número real de fotograma, no la cantidad de detecciones. Si el modelo pierde un coche un instante, la velocidad no se dispara.
- No mostramos velocidad hasta tener al menos medio segundo de recorrido.
- Ajustamos una recta a varias posiciones, en vez de restar dos puntos, para reducir el temblor de las cajas.
- Fuera de la zona calibrada no se muestra velocidad.
- La recta se ajusta al último segundo. Si las posiciones se apartan más de 1 m de ella, la caja ha saltado y no se da velocidad.
- `python -m radar cenital VIDEO --escena TOML` guarda la vista desde arriba.

**Calibración de Oslo.** No hemos medido la calzada en persona; las medidas salen de datos oficiales:

- La línea de aviso noruega es de 9 m de trazo y 3 m de hueco. Con ella se ajustó un modelo de cámara. Fuente: catálogo de datos de Statens vegvesen y SINTEF (`produktspesifikasjon/99.pdf`), para vías de más de 50 km/h.
- Las líneas cortas dieron un periodo cercano a 4 m, que es la separación de 2 m + 2 m del mismo catálogo; con 3 + 3 m el ajuste era mucho peor. Se fijó en 4 m.
- Comprobación con datos que no entraron en el ajuste: el carril mide 3,4 m, y entre dos farolas salen de 43,7 a 46,2 m, frente a 49,5 m en la base oficial NVDB (del 7 al 12 % menos). La segunda farola está fuera del tramo calibrado.
- Al añadir las farolas al ajuste, las distancias dentro del tramo cambian menos de un 2,5 %.

**Resultado (31 de diciembre de 2026), `e6_oslo.mp4`:**

| Sentido | Con velocidad | Mediana | 90 % central |
|---|---|---|---|
| Se acerca | 157 de 157 | 71 km/h | 55 a 86 |
| Se aleja | 148 de 148 | 70 km/h | 58 a 86 |

- El límite oficial cerca de la cámara es de 80 km/h.
- La velocidad de un mismo vehículo varía 1,4 km/h (mediana) al recorrer el tramo. Eso mide la estabilidad, no el acierto.
- **Margen orientativo: un 10 %.** Es una estimación a partir de las farolas, no un error medido. Si la escala falla, falla igual para todos.
- El error real solo se conocerá con un coche de velocidad conocida. Hasta entonces, «velocidad estimada, sin validar».

**Terminada cuando:** las pruebas con trayectorias inventadas de velocidad conocida dan el valor correcto y, si podemos grabar un coche con velocidad conocida (GPS o control de crucero), publicamos el error medido. Sin esa grabación, el panel mostrará «velocidad estimada, sin validar».

**Aprenderás:** perspectiva, homografía y por qué toda medida necesita un margen de error.

### Fase 4. Mapa de calor

**Objetivo:** ver las zonas más transitadas.

| Función | Qué hace |
|---|---|
| `MapaCalor.acumular(vehiculos, fotograma)` | Suma la posición de cada vehículo |
| `MapaCalor.exportar(fondo, medida)` | Genera la imagen final sobre la calle, con su leyenda |
| `fondo_sin_trafico(fotogramas)` | Obtiene la calle vacía para usarla de fondo |
| `elegir_encuadre(resolucion, escena)` | Elige el recorte 9:16, centrado en la línea de conteo |

Un coche parado en un semáforo sumaría en cada fotograma y lo taparía todo. Por eso haremos dos mapas: **paso** (cada vehículo cuenta una vez por celda) y **permanencia** (cuenta el tiempo).

Decisiones:

- La huella de cada vehículo mide un 20 % del ancho de su caja. Con un 50 % se solapaban los carriles y lo más intenso del mapa caía entre ambos, donde no circula casi nadie.
- Los colores van de oscuro a claro en un solo tono, sobre la calle en gris. La leyenda da la cifra real del máximo.
- El fondo de la imagen sale más intenso porque cada punto abarca más metros. Los mapas comparan carriles a la misma distancia.
- El encuadre vertical es fijo. Las etiquetas se dibujan después de ampliar, para que salgan nítidas.

**Terminada cuando:** ambos mapas coinciden con lo que se ve en el vídeo y tienes una versión horizontal y otra vertical listas para enseñar.

**Resultado (31 de diciembre de 2026), `e6_oslo.mp4`:** los dos mapas muestran los cuatro carriles que se ven en el vídeo; por el punto más transitado pasan 99 vehículos. Hay versión horizontal y vertical. Los 305 cruces de la base de datos son idénticos a los del programa y emparejan los 302 del conteo a ojo. Con todo activado, el análisis tarda 13 minutos para 5 de vídeo.

**Aquí ya hay un proyecto completo sin web.** Escribiremos un `README.md` para el portfolio con capturas, errores medidos y límites, y decidirás si seguimos con las fases 5 y 6.

**Aprenderás:** acumulación de datos espaciales y cómo un gráfico puede engañar.

### Fase 5. Guardar y servir los datos

**Objetivo:** conservar los resultados y poder consultarlos.

| Tabla | Contenido |
|---|---|
| `analisis` | Vídeo, escena, fecha, modelo, estado |
| `vehiculos` | ID, tipo, primer y último instante, velocidad mediana |
| `cruces` | Vehículo, línea, sentido, instante |
| `posiciones` | Vehículo, instante, posición en píxeles y metros |

**Base de datos hecha en la fase 4** (`almacen.py`, comando `consultar`). Cada análisis se añade sin borrar los anteriores; las pruebas con `--max-fotogramas` no se guardan. Las tablas guardan números de fotograma, que son exactos, y los FPS para pasarlos a segundos. El estado y el progreso no se guardan: solo importan mientras dura el análisis.

Guardar las posiciones permite corregir la calibración y recalcular velocidades sin volver a usar la GPU.

| Ruta de la API | Qué devuelve |
|---|---|
| `POST /api/analisis` | Inicia el análisis de un vídeo de `datos/` |
| `GET /api/analisis` | Lista de análisis |
| `GET /api/analisis/{id}` | Datos del análisis y cada cruce con su instante, tipo, sentido, carril y velocidad |
| `GET /api/analisis/{id}/cruces.csv` | Lo mismo, para Excel |
| `GET /api/analisis/{id}/video` | Vídeo procesado |
| `GET /api/videos` | Vídeos disponibles y las escenas que les sirven |
| `GET /api/trabajo` y `DELETE /api/trabajo` | Progreso del análisis en marcha y cancelarlo |

Las gráficas se calculan en el panel a partir de los cruces: una sola fuente evita que dos cifras no coincidan.

La API solo escucha en tu ordenador. Procesa un vídeo a la vez para no agotar la GPU.

**Terminada cuando:** los totales de la API coinciden con los del vídeo.

**Aprenderás:** bases de datos, API y trabajos en segundo plano.

### Fase 6. Panel web

**Objetivo:** consultar todo sin usar la terminal.

- **Lista de análisis** con su estado y progreso.
- **Detalle:** vídeo procesado, totales, vehículos por minuto, reparto por tipo y sentido, tráfico por carril y distribución de velocidades.
- **Exportar** a CSV.

**Sin mapa de calor.** En una autovía solo dibuja la calzada, porque todos pasan por ella. Lo sustituye el reparto por carril, que se deduce de las posiciones en metros. El mapa sigue en la terminal con `--calor` y puede servir en cruces o rotondas.

El panel se compila como archivos sueltos y lo sirve Python: Node solo hace falta para modificarlo.

**Terminada cuando:** puedes lanzar un análisis y entender el resultado solo desde el navegador, también en el móvil.

**Aprenderás:** cómo se conectan una web y un programa de Python.

### Fase 7. Ficha por vehículo, panel nuevo y directo

**Objetivo:** saber más de cada vehículo y ver una autovía en tiempo real.

- **Ficha:** tipo, sentido, carril y cambio de carril; velocidad habitual, mínima y máxima y su gráfica a lo largo del tramo; cuándo se le ve, metros medidos y segundos con el de delante. Se abre al pulsar el vehículo en el vídeo, en la calzada o en la tabla.
- **Seguimientos dudosos:** si un vehículo salta más de lo físicamente posible, la ficha lo avisa y no se da por bueno un cambio de carril.
- **Explicación de la velocidad:** una ventana cuenta el método, el margen y la cuenta real del vehículo elegido.
- **Cómo circula el tráfico:** por carril y en total, vehículos por hora, vehículos por km, velocidad que no supera el 85 %, cuántos pasan del límite (y del límite más el 10 % de margen), metros con el de delante y porcentaje de pesados. Sin calibración solo salen los que no dependen de la velocidad. El límite es `limite_kmh` en la escena.
- **Panel con shadcn/ui:** tabla con filtros y orden, reproductor propio y gráficas. Sustituye a la decisión anterior de no usarlo, a petición del usuario.
- **Avisos en el directo** (`avisos.py`): vehículo parado, en sentido contrario o circulando por el arcén, y atasco. Se detallan más abajo.
- **Directo:** E6 Sandstuveien (Oslo), la misma cámara del vídeo de prueba, y otras cinco noruegas sin calibrar: cuentan, pero no miden la velocidad. Solo se abren las cámaras de `camaras.toml`, de una en una; `nota` avisa en el panel de lo que falta por comprobar.
- **Rediseño del panel**, a petición del usuario: lista de cámaras y vídeos a la izquierda, cifras principales en una franja, vídeo junto a la comparación por sentido, y carriles, vehículos y gráficas en pestañas. La interfaz es neutra: el azul y el naranja quedan solo para los dos sentidos.

**Cómo funciona el directo.** FFmpeg lee la emisión y entrega 12,5 imágenes por segundo, la mitad de las de la cámara, porque la GPU no llega a todas. Cada una pasa por la misma cadena que un vídeo y se envía al panel, sin pixelar por decisión del usuario: solo se ve en su ordenador. Las zonas que ya pixela el operador de la cámara siguen así. No se guarda nada en el disco. Si la GPU no da abasto, se salta imágenes en vez de acumular retraso; cada una conserva su número real para que el seguimiento y la velocidad sigan siendo correctos, y el panel avisa. Si la emisión se corta, reintenta cinco veces; si nadie mira durante un minuto, se para. El directo y los análisis no pueden coincidir porque comparten la GPU.

**Cómo se decide cada aviso.** Todo sale de las posiciones en metros, solo en el tramo calibrado:

| Aviso | Cuándo salta |
|---|---|
| Parado | Se mueve menos de 1 m en 5 segundos y no hay atasco en su sentido |
| Sentido contrario | Retrocede más de 8 m respecto a su carril, de forma continua y durante al menos 1 segundo. Un salto del seguimiento no cuenta |
| Arcén | Pasa 1 segundo entero fuera de los carriles. Pisar la línea no cuenta |
| Atasco | Al menos 4 vehículos de un sentido, con mediana por debajo de 30 km/h, durante 10 segundos. Termina al pasar de 40 km/h |

El sentido de cada carril y los arcenes se indican en la escena (`carriles_se_acercan` y `arcenes_m`); sin ellos, esos avisos no se vigilan. Lo que ya estaba parado al abrir el directo no se avisa: no se distingue de una señal o una sombra. Los avisos no se guardan.

**Terminada cuando:** contar a 12,5 imágenes por segundo da casi lo mismo que a 25 y el directo mantiene ese ritmo.

**Resultado:**

| Prueba | Resultado |
|---|---|
| `e6_oslo.mp4` a 12,5 imágenes por segundo | 304 vehículos frente a 305; diferencia de velocidad mediana de 0,1 km/h |
| Capacidad del equipo | 18 imágenes por segundo, por encima de las 12,5 necesarias |
| Saltando imágenes, primeros 75 segundos de Oslo (78 vehículos) | A 7,3 por segundo, 77; a 6,25, 74; a 5, 55. Por debajo de 6 no es fiable |
| Directo de noche, 90 segundos con la carretera seca, comparado a ojo | 94 de 94, sin duplicados |

**Cámaras añadidas (31 de diciembre, de noche, menos de un minuto cada una):** Furuset marca vehículos en 66 de las 95 imágenes con movimiento grande y cuenta; Forus, en ninguna de 39, porque la imagen llega muy comprimida y ya pixelada. En Karlshus, Fidjane e Ingedal no cruzó ningún vehículo marcado: hay que repetirlas de día.

**Sin comprobar:** lluvia, niebla, sesiones de varias horas y los cuatro avisos con incidentes reales: solo se han probado con trayectorias inventadas.

**Aprenderás:** qué cambia al pasar de un archivo a una emisión que no termina.

## 7. Comandos previstos

Ya funcionan `comprobar`, `detectar`, `medir`, `escena` y `analizar`. Los demás se crearán en su fase.

```text
uv run python -m radar comprobar
uv run python -m radar detectar datos/imagenes/atasco.jpg
uv run python -m radar medir datos/imagenes/atasco_1080.jpg
uv run python -m radar configurar datos/calle.mp4
uv run python -m radar escena datos/videos/autovia.mp4 --sobrescribir
uv run python -m radar analizar datos/videos/autovia.mp4 --escena escenas/autovia.toml
uv run python -m radar servir
```

Usamos `python -m` a propósito: evita crear ejecutables propios que Smart App Control podría bloquear.

## 8. Skills, MCP y agentes

Son ayudas para mí mientras desarrollo. El programa no depende de ellas.

| Herramienta | Tipo | Cuándo |
|---|---|---|
| context7 | MCP | Consultar documentación actual antes de usar una librería |
| Navegador integrado | MCP | Probar el panel de verdad (fase 6) |
| `dataviz` | Skill | Antes de diseñar las gráficas (fase 6) |
| `frontend-design` | Skill | Diseño del panel (fase 6) |
| `accessibility` | Skill | Revisión final del panel (fase 6) |
| `code-review` | Skill | Al cerrar cada fase |

No hacen falta Supabase, Neon, Vercel ni Stripe: todo funciona en tu ordenador. Tampoco agentes propios; crearíamos una skill solo si repetimos varias veces el mismo proceso, por ejemplo calibrar una escena.

## 9. Riesgos y límites

| Riesgo | Qué hacemos |
|---|---|
| Smart App Control bloquea una librería | Fase 0, con las alternativas de la sección 4 |
| Un coche tapa a otro y cambia el ID | Línea de conteo en una zona despejada y cámara elevada |
| Calibración mala, velocidad mala | Vista cenital para revisar, medidas reales y validación |
| La cámara vibra o se mueve | Trípode. Si cambia el encuadre, se recalibra |
| Noche, lluvia o contraluz | Lo medimos aparte; al principio usamos vídeos de día |
| Furgonetas | El modelo no tiene esa clase: saldrán como coche o camión |
| Poco espacio en disco | Podemos llevar `datos/` a D: |

### Privacidad

Grabar la vía pública puede implicar tratar datos personales, porque aparecen personas y matrículas. Por eso:

- `--sin-pixelar` lo desactiva solo para pruebas internas; ese vídeo no se publica.
- El directo se muestra sin pixelar y no se guarda. No se publican capturas suyas.
- El pixelado de los vídeos está activado por defecto desde la fase 1. Es aproximado y puede fallar: **revisa el vídeo antes de publicarlo**.
- No guardamos matrículas, caras ni recortes de vehículos.
- Los vídeos no se suben a ningún servicio.
- No usamos imágenes de las cámaras del Ayuntamiento: está prohibido grabarlas.
- Preferimos vídeos con licencia libre o grabaciones cortas. Una cámara permanente hacia la calle exige revisar antes la normativa de protección de datos.

## 10. Ampliaciones posibles

Solo si las pides, después de la fase 6:

- Detección de casi-choques.
- Vídeo en directo desde el móvil.
- Buscar por texto («furgoneta blanca») con un modelo tipo SAM 3. Antes habría que revisar su licencia.
- Entrenar el modelo con tus propias imágenes para distinguir furgonetas.
- Vídeo explicativo del proyecto para redes.

## 11. Glosario

| Término | Significado |
|---|---|
| Fotograma | Cada una de las fotos que forman un vídeo |
| FPS | Fotogramas por segundo |
| Inferencia | Usar un modelo ya entrenado para obtener un resultado |
| Detección | Encontrar objetos y rodearlos con una caja |
| Segmentación | Obtener la silueta exacta, píxel a píxel |
| Máscara | Esa silueta |
| Confianza | Lo seguro que está el modelo, de 0 a 1 |
| Seguimiento (tracking) | Reconocer el mismo objeto a lo largo del vídeo |
| Homografía | Transformación entre la imagen y el plano de la calle |
| CUDA | Tecnología de NVIDIA para calcular en la GPU |
| API | Forma en que un programa pide datos a otro |

## 12. Decisiones tomadas y pendientes

| Tema | Decisión |
|---|---|
| Vídeos | Clip gratuito para empezar; grabación propia en Valencia desde la fase 3 |
| Panel web | Sí, pero al final (fases 5 y 6) |
| Objetivo | Aprender, portfolio y redes |
| Validar la velocidad con un coche real | Pendiente: hace falta un vídeo propio con un coche de velocidad conocida |
| Comparar con los sensores oficiales | Pendiente; depende de dónde se grabe |
