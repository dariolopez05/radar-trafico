# Radar de tráfico

Analiza vídeos de calle con cámara fija: segmenta y sigue vehículos, los cuenta, estima su velocidad y genera mapas de calor. El alcance, las fases y los criterios de cierre están en `PLAN.md`; léelo antes de trabajar.

## Estado

Fases 0 a 7 hechas: entorno, detector, seguimiento, pixelado, exportación, escenas, conteo (305 contados frente a 302 reales en `e6_oslo.mp4`), calibración, velocidad, mapas de calor, vídeo vertical, base de datos, API, panel web con ficha por vehículo, y cámara en directo con avisos. La velocidad está sin validar con un coche real. Actualiza esta sección al cerrar cada fase.

## Forma de trabajar

- Habla en español. El usuario quiere entender el proyecto: explica qué vas a hacer y por qué antes de cada paso, y qué hace el código después.
- Una fase cada vez. No empieces la siguiente sin el visto bueno del usuario.
- Una fase se cierra cuando cumple su «Terminada cuando», con el resultado medido, no supuesto.
- No añadas nada de «Fuera del alcance» ni de «Ampliaciones» sin que lo pida.
- Si cambia una decisión, actualiza `PLAN.md` en el mismo cambio.

## Entorno

- Windows 11, RTX 3060 de 12 GB, Python 3.12 con `uv`.
- PyTorch fijado en `2.11.0+cu128` (con `torchvision 0.26.0+cu128`), desde el índice `https://download.pytorch.org/whl/cu128` marcado como `explicit`. PyPI instala en Windows una versión sin CUDA.
- Smart App Control está activo y bloquea binarios sin reputación. Un `ImportError` de DLL puede venir de ahí: mira el registro `Microsoft-Windows-CodeIntegrity/Operational`, evento 3077. No desactives la protección ni lo propongas como primera opción.
- La primera carga de PyTorch tras instalar puede tardar más de un minuto; no es un cuelgue.
- Comprobaciones: `uv run python -m pytest`, `uv run python -m ruff check .` y `uv run python -m ruff format --check .`.
- Mide el rendimiento sin otros procesos usando la GPU.
- Ejecuta los módulos con `uv run python -m ...`, no con ejecutables generados.

## Reglas técnicas

- Consulta la documentación de la versión instalada antes de usar una librería.
- Dependencias con licencia permisiva. No añadas Ultralytics (AGPL-3.0) ni `rfdetr[plus]` (PML 1.0).
- OpenCV entrega BGR y RF-DETR espera RGB: convierte antes de `predict`.
- Los ID de clase de RF-DETR preentrenado son: persona 1, bicicleta 2, coche 3, moto 4, autobús 6, camión 8. No son los de YOLO.
- En RF-DETR usa `model.inference(...)`; `optimize_for_inference()` está obsoleto.
- `ByteTrackTracker` marca con `tracker_id == -1` las detecciones sin confirmar: descártalas antes de contar o medir. Pásale los FPS del vídeo.
- Para contar, medir y acumular calor usa el punto inferior central de la caja. `sv.LineZone` usa por defecto las cuatro esquinas: indícale `triggering_anchors`.
- No bajes `RESOLUCION` (768) en `detector.py`: con el valor de fábrica se funden los coches lejanos.
- Las detecciones de menos de 0,45 de confianza prolongan un ID, pero no crean uno nuevo.
- `FiltroInmoviles` oculta lo que nunca se ha movido. El pixelado usa todas las detecciones, también las que el filtro oculta.
- Límite conocido: un vehículo con remolque puede contar como dos o tres.
- Al cambiar detector, seguimiento o conteo, repite la comparación con `datos/referencias/e6_oslo.json`.
- `Contador.actualizar` se llama en todos los fotogramas, también sin vehículos.
- Orden fijo: detectar, seguir, filtrar inmóviles, limitar a la zona, contar, medir, acumular calor, pixelar y dibujar. Nada se guarda ni exporta antes de pixelar, salvo con `--sin-pixelar`, que es solo para pruebas internas del usuario. No publiques capturas del directo.
- Al cambiar detector, seguimiento o pixelado, revisa el vídeo de prueba: ID que nacen o mueren en mitad de la calzada, y recortes de vehículos cercanos.
- Calcula el tiempo con el índice real del fotograma, nunca con el número de detecciones.
- Muestra siempre la velocidad como «estimada, sin validar» mientras no se compare con un coche de velocidad conocida.
- Cada escena necesita su propia `[calibracion]`. Revísala con `python -m radar cenital`: carriles rectos, paralelos y de anchura constante.
- No redondees las posiciones en metros antes de calcular la velocidad.
- El panel no muestra mapas de calor: en una autovía no aportan nada (decisión del usuario). Los carriles se deducen en `carriles.py`.
- La API no importa `radar.pipeline` al arrancar, para que el panel abra sin cargar PyTorch.
- `Analizador` (`pipeline.py`) es la cadena común de vídeos y directo: cámbiala ahí, no en cada uno.
- El directo solo abre cámaras de `camaras.toml`, no guarda imágenes, se muestra sin pixelar (decisión del usuario) y no coincide con un análisis: comparten la GPU. Va a 12,5 imágenes por segundo; si la GPU no llega, se salta imágenes y conserva su número real.
- Si se mueve la cámara de Oslo, hay que recalibrar su escena y medir otra vez `limites_carriles_m`.
- Las cámaras nuevas de `camaras.toml` llevan `nota` con lo que falta por comprobar: quítala solo tras comparar el conteo a ojo.
- Al probar emisiones públicas, conecta de una en una: Caltrans responde 403 tras una ráfaga de conexiones simultáneas.
- Diseño del panel: interfaz neutra, IBM Plex Sans, azul y naranja solo para los sentidos, rojo solo para avisos.
- Un vehículo `dudoso` dio un salto imposible en el seguimiento: no saques conclusiones de su carril.
- Los avisos del directo están en `avisos.py`. Al cambiar sus umbrales, el tráfico normal de `e6_oslo.mp4` debe seguir dando cero avisos. No los presentes como válidos para emergencias.
- `arcenes_m` se mide por el apoyo de la caja, que cae más a la derecha que el centro real del vehículo.
- `limite_kmh` de la escena es opcional: ponlo solo con una fuente oficial. Los excesos se muestran siempre junto a los que superan también el margen del 10 %.
- `explicacion.tsx` cuenta en la web cómo se calcula la velocidad: si cambia `velocidad.py` o el margen, actualízala.
- El panel usa shadcn/ui (base `base-nova`, sobre Base UI: `render`, no `asChild`). Los componentes están en `web/components/ui`.
- Panel en `web/`: `npm run build` genera `web/out`, que sirve `python -m radar servir`. Tras cambiarlo, vuelve a compilar.
- Lee el vídeo fotograma a fotograma; no lo cargues entero en memoria.

## Privacidad

- No implementes lectura de matrículas ni reconocimiento facial.
- El pixelado va activado por defecto. No guardes recortes de personas ni vehículos.
- No captures ni proceses las cámaras de `camaras.valencia.es`: el Ayuntamiento prohíbe grabar y difundir sus imágenes.
- Anota en `FUENTES.md` origen, autor y licencia de cada vídeo antes de usarlo.
- No subas vídeos ni fotogramas del usuario a servicios externos.
- `datos/` nunca va a git. La API escucha solo en `127.0.0.1`.

## Código

- Nombres de dominio en español, sin tildes ni eñes en los identificadores.
- Anotaciones de tipo en las funciones públicas. Comentarios solo para explicar el porqué.
- Un módulo por paso de la cadena; `pipeline.py` los une.
- La lógica de conteo, calibración y velocidad se prueba con datos sintéticos, sin GPU ni vídeo.
