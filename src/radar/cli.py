"""Comandos del proyecto: uv run python -m radar <comando>."""

import argparse
import sys
from pathlib import Path


def _comprobar(_: argparse.Namespace) -> int:
    from radar.entorno import comprobar_entorno

    resultados = comprobar_entorno()
    for r in resultados:
        print(f"[{'OK' if r.correcto else 'FALLO'}] {r.nombre}: {r.detalle}")
    return 0 if all(r.correcto for r in resultados) else 1


def _leer_imagen(ruta: Path):
    from radar.imagenes import leer_imagen

    try:
        return leer_imagen(ruta)
    except (OSError, ValueError) as error:
        raise SystemExit(f"No se puede leer la imagen: {error}") from error


def _detectar(args: argparse.Namespace) -> int:
    import supervision as sv

    from radar.detector import CLASES, Detector
    from radar.imagenes import guardar_imagen

    imagen = _leer_imagen(args.imagen)
    detecciones = Detector(args.modelo).detectar(imagen)
    etiquetas = [
        f"{CLASES[int(clase)]} {confianza:.0%}"
        for clase, confianza in zip(detecciones.class_id, detecciones.confidence, strict=True)
    ]
    resultado = sv.MaskAnnotator().annotate(imagen.copy(), detecciones)
    resultado = sv.LabelAnnotator(text_scale=0.4, text_padding=3).annotate(
        resultado, detecciones, etiquetas
    )
    guardar_imagen(args.salida, resultado)
    print(f"{len(detecciones)} detecciones -> {args.salida}")
    for etiqueta in etiquetas:
        print(f"  {etiqueta}")
    return 0


def _medir(args: argparse.Namespace) -> int:
    from radar.rendimiento import medir_rendimiento

    imagen = _leer_imagen(args.imagen)
    for tamano in args.modelos:
        r = medir_rendimiento(tamano, imagen)
        print(
            f"{r.tamano:<7} {r.fps:6.1f} FPS | mediana {r.ms_mediana:.1f} ms | "
            f"p95 {r.ms_p95:.1f} ms | {r.memoria_mb:.0f} MB | {r.detectados} detecciones"
        )
    return 0


def _escena(args: argparse.Namespace) -> int:
    from dataclasses import replace

    from radar.config import ErrorEscena, cargar_escena, guardar_escena
    from radar.editor import elegir_puntos
    from radar.video import ErrorVideo, leer_fotogramas

    salida = args.salida or Path("escenas") / f"{args.video.stem}.toml"
    if salida.exists() and not args.sobrescribir:
        raise SystemExit(f"Error: ya existe {salida}. Usa --sobrescribir para reemplazarla")
    try:
        fotograma = next(leer_fotogramas(args.video), None)
        if fotograma is None:
            raise ErrorVideo(f"El vídeo no tiene fotogramas legibles: {args.video}")
        # El editor solo marca zona y línea: sin esto, reemplazar la escena borraría sus medidas.
        # Se lee antes de abrirlo para que un archivo dañado no haga perder los puntos marcados.
        anterior = cargar_escena(salida) if salida.exists() else None
        escena = elegir_puntos(fotograma, salida.stem)
        if anterior:
            escena = replace(escena, limite_kmh=anterior.limite_kmh)
        if anterior and anterior.resolucion == escena.resolucion:
            escena = replace(escena, calibracion=anterior.calibracion)
        guardar_escena(escena, salida)
    except (ErrorEscena, ErrorVideo) as error:
        raise SystemExit(f"Error: {error}") from error
    print(f"Escena guardada en {salida}")
    return 0


def _cenital(args: argparse.Namespace) -> int:
    from radar.calibracion import Calibrador
    from radar.config import ErrorEscena, cargar_escena
    from radar.imagenes import guardar_imagen
    from radar.privacidad import Pixelador
    from radar.video import ErrorVideo, leer_fotogramas

    try:
        escena = cargar_escena(args.escena)
        if escena.calibracion is None:
            raise ErrorEscena(f"{args.escena} no tiene bloque [calibracion]")
        fotograma = next(leer_fotogramas(args.video), None)
        if fotograma is None:
            raise ErrorVideo(f"El vídeo no tiene fotogramas legibles: {args.video}")
        escena.comprobar_resolucion((fotograma.shape[1], fotograma.shape[0]))
    except (ErrorEscena, ErrorVideo) as error:
        raise SystemExit(f"Error: {error}") from error

    from radar.detector import Detector

    fotograma = Pixelador().aplicar(fotograma, Detector(confianza=0.25).detectar(fotograma))
    guardar_imagen(args.salida, Calibrador(escena.calibracion).vista_cenital(fotograma))
    print(f"Vista cenital guardada en {args.salida}")
    return 0


def _analizar(args: argparse.Namespace) -> int:
    import sqlite3
    import time
    from collections import Counter
    from statistics import median

    from radar.almacen import Almacen
    from radar.config import ErrorEscena, cargar_escena
    from radar.pipeline import procesar_video, ruta_calor
    from radar.video import ErrorVideo

    def avisar(hechos: int, total: int | None) -> None:
        if hechos % 50 == 0 or hechos == total:
            print(f"  {hechos}/{total or '?'} fotogramas", flush=True)

    # El nombre distinto evita publicar por error la versión sin proteger.
    sufijo = "SIN_PIXELAR" if args.sin_pixelar else "analizado"
    salida = args.salida or Path("datos/salidas") / f"{args.video.stem}_{sufijo}.mp4"
    vertical = salida.with_name(f"{salida.stem}_vertical.mp4") if args.vertical else None
    # Se abre antes de analizar: si la base de datos falla, mejor saberlo ahora que al final.
    almacen = Almacen()
    inicio = time.perf_counter()
    try:
        resumen = procesar_video(
            args.video,
            salida,
            args.modelo,
            args.audio,
            args.max_fotogramas,
            avisar,
            pixelar=not args.sin_pixelar,
            escena=cargar_escena(args.escena) if args.escena else None,
            calor=args.calor,
            vertical=vertical,
        )
    except (ErrorEscena, ErrorVideo) as error:
        raise SystemExit(f"Error: {error}") from error
    segundos = time.perf_counter() - inicio
    print(f"{resumen.fotogramas} fotogramas en {segundos:.0f} s -> {salida}")
    if vertical:
        print(f"Versión vertical -> {vertical}")
    if args.calor:
        for medida in ("paso", "permanencia"):
            print(f"Mapa de {medida} -> {ruta_calor(salida, medida)}")
    if args.sin_pixelar:
        print("AVISO: vídeo sin pixelar, solo para uso interno. No lo publiques.")
    if resumen.incompleto:
        print(
            f"AVISO: el vídeo declara {resumen.esperados} fotogramas y solo se han podido leer "
            f"{resumen.fotogramas}. Puede estar dañado; los resultados son parciales."
        )
    print(f"{len(resumen.tipo_por_id)} ID asignados: {dict(Counter(resumen.tipo_por_id.values()))}")
    for (linea, sentido), tipos in resumen.totales.items():
        print(f"{linea}, {sentido}: {tipos.total()} {dict(tipos)}")
    for cruce in resumen.cruces:
        tipo = resumen.tipo_por_id[cruce.identificador]
        momento = cruce.fotograma / resumen.fps
        velocidad = resumen.velocidad_por_id.get(cruce.identificador)
        medida = f", {velocidad:.0f} km/h" if velocidad is not None else ""
        print(
            f"  {momento:7.2f} s  #{cruce.identificador} {tipo}, {cruce.linea}, "
            f"{cruce.sentido}{medida}"
        )
    for linea, sentido in resumen.totales:
        medidas = [
            resumen.velocidad_por_id[c.identificador]
            for c in resumen.cruces
            if (c.linea, c.sentido) == (linea, sentido)
            and c.identificador in resumen.velocidad_por_id
        ]
        if medidas:
            print(
                f"{linea}, {sentido}: mediana {median(medidas):.0f} km/h en {len(medidas)} "
                "vehículos (velocidad estimada, sin validar)"
            )
    # Las pruebas recortadas no se guardan: sus totales se confundirían con los reales.
    if args.max_fotogramas is None:
        # Va al final para que un fallo de la base de datos no oculte los resultados.
        try:
            numero = almacen.guardar(resumen, args.video, args.escena, args.modelo, salida)
        except sqlite3.Error as error:
            raise SystemExit(f"Error: el análisis no se ha guardado: {error}") from error
        print(f"Guardado como análisis {numero}")
    else:
        almacen.olvidar_video(salida)
    return 0


def _consultar(args: argparse.Namespace) -> int:
    from radar.almacen import BASE_DATOS, Almacen

    if not BASE_DATOS.exists():
        raise SystemExit("Todavía no hay análisis guardados")
    almacen = Almacen()
    lista = almacen.listar()
    if args.numero is None:
        for a in lista:
            aviso = " (incompleto)" if a.incompleto else ""
            print(
                f"{a.id:>4}  {a.fecha[:16].replace('T', ' ')}  {a.video}  "
                f"{a.fotogramas / a.fps:.0f} s, {a.vehiculos} ID, {a.cruces} cruces{aviso}"
            )
        return 0
    elegido = next((a for a in lista if a.id == args.numero), None)
    if elegido is None:
        raise SystemExit(f"No existe el análisis {args.numero}")
    print(f"Análisis {elegido.id}: {elegido.video}, {elegido.fecha[:16].replace('T', ' ')}")
    for s in almacen.por_sentido(elegido.id):
        medida = ""
        if s.velocidad_mediana is not None:
            medida = f", mediana {s.velocidad_mediana:.0f} km/h (estimada, sin validar)"
        print(f"  {s.linea}, {s.sentido}: {s.tipos.total()} {dict(s.tipos)}{medida}")
    minutos = almacen.por_minuto(elegido.id)
    for minuto in range(max(minutos, default=-1) + 1):
        print(f"  minuto {minuto + 1}: {minutos[minuto]} cruces")
    return 0


def _servir(args: argparse.Namespace) -> int:
    import uvicorn

    from radar.api import Carpetas, crear_app

    if not Carpetas().web.is_dir():
        print("El panel no está compilado: ejecuta «npm ci» y «npm run build» en la carpeta web")
    print(f"Panel en http://127.0.0.1:{args.puerto} (Ctrl+C para cerrar)")
    # Dirección fija a propósito: el panel no debe verse desde otros equipos de la red.
    uvicorn.run(
        crear_app(),
        host="127.0.0.1",
        port=args.puerto,
        log_level="warning",
        # El vídeo en directo no termina nunca: sin límite, Ctrl+C esperaría para siempre.
        timeout_graceful_shutdown=3,
    )
    return 0


def _entero_positivo(texto: str) -> int:
    valor = int(texto)
    if valor < 1:
        raise argparse.ArgumentTypeError("debe ser 1 o más")
    return valor


def main() -> int:
    # La consola de Windows puede no usar UTF-8 y romper las tildes.
    sys.stdout.reconfigure(encoding="utf-8")
    tamanos = ("nano", "small", "medium")
    parser = argparse.ArgumentParser(prog="radar", description="Radar de tráfico")
    comandos = parser.add_subparsers(required=True)

    comprobar = comandos.add_parser("comprobar", help="revisa librerías y GPU")
    comprobar.set_defaults(funcion=_comprobar)

    detectar = comandos.add_parser("detectar", help="detecta vehículos en una imagen")
    detectar.add_argument("imagen", type=Path)
    detectar.add_argument("--modelo", choices=tamanos, default="medium")
    detectar.add_argument("--salida", type=Path, default=Path("datos/salidas/deteccion.jpg"))
    detectar.set_defaults(funcion=_detectar)

    medir = comandos.add_parser("medir", help="mide la velocidad de los modelos")
    medir.add_argument("imagen", type=Path)
    medir.add_argument("--modelos", nargs="+", choices=tamanos, default=list(tamanos))
    medir.set_defaults(funcion=_medir)

    escena = comandos.add_parser("escena", help="marca la calzada y la línea con el ratón")
    escena.add_argument("video", type=Path)
    escena.add_argument("--salida", type=Path)
    escena.add_argument("--sobrescribir", action="store_true")
    escena.set_defaults(funcion=_escena)

    cenital = comandos.add_parser("cenital", help="muestra desde arriba el tramo calibrado")
    cenital.add_argument("video", type=Path)
    cenital.add_argument("--escena", type=Path, required=True)
    cenital.add_argument("--salida", type=Path, default=Path("datos/salidas/cenital.jpg"))
    cenital.set_defaults(funcion=_cenital)

    analizar = comandos.add_parser("analizar", help="sigue los vehículos de un vídeo")
    analizar.add_argument("video", type=Path)
    analizar.add_argument("--modelo", choices=tamanos, default="medium")
    analizar.add_argument("--salida", type=Path)
    analizar.add_argument(
        "--escena", type=Path, help="archivo TOML; activa el conteo y la velocidad"
    )
    analizar.add_argument("--audio", action="store_true", help="conserva el sonido original")
    analizar.add_argument("--max-fotogramas", type=_entero_positivo, help="para pruebas rápidas")
    analizar.add_argument(
        "--sin-pixelar",
        action="store_true",
        help="solo para pruebas internas: deja ver matrículas y personas",
    )
    analizar.add_argument("--calor", action="store_true", help="crea los dos mapas de calor")
    analizar.add_argument("--vertical", action="store_true", help="añade un vídeo 9:16")
    analizar.set_defaults(funcion=_analizar)

    consultar = comandos.add_parser("consultar", help="muestra los análisis guardados")
    consultar.add_argument("numero", type=_entero_positivo, nargs="?")
    consultar.set_defaults(funcion=_consultar)

    servir = comandos.add_parser("servir", help="abre el panel web en este ordenador")
    servir.add_argument("--puerto", type=_entero_positivo, default=8000)
    servir.set_defaults(funcion=_servir)

    args = parser.parse_args()
    return args.funcion(args)
