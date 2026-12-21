#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TSS — Transcripcion local con el modelo GRANDE de Vosk (vosk-model-es-0.42)
===========================================================================

Que hace
--------
Extrae el audio del video de un episodio y lo transcribe en espanol, con el
tiempo de inicio y fin de cada palabra.

Como se usa
-----------
    python3 transcribir_local.py <carpeta-del-episodio>

La carpeta es relativa a la de este script y tiene que contener el video.

Es RESUMIBLE: guarda un checkpoint despues de cada tramo. Si lo cortas o se
cierra la terminal, volve a lanzar el mismo comando y sigue donde iba.

Salida
------
    <episodio>/trabajo/transcripcion_vosk.json
"""

import json
import os
import shutil
import subprocess
import sys
import time
import wave
import zipfile

RAIZ = os.path.dirname(os.path.abspath(__file__))
MODELO_ZIP = os.path.join(RAIZ, "vosk-model-es-0.42.zip")
MODELO_DIR = os.path.join(RAIZ, "vosk-model-es-0.42")
TRAMO = 300.0  # segundos de audio por tramo (checkpoint despues de cada uno)


def log(msg):
    print(msg, flush=True)


def paso(n, msg):
    log("\n[%d/5] %s" % (n, msg))


# ---------------------------------------------------------------- dependencias
def asegurar_vosk():
    try:
        import vosk  # noqa: F401
    except ImportError:
        sys.exit("ERROR: falta vosk. Instala las dependencias con:\n"
                 "       python3 -m pip install -r requirements.txt")


# ---------------------------------------------------------------------- modelo
def asegurar_modelo():
    if os.path.isdir(MODELO_DIR) and os.path.exists(
        os.path.join(MODELO_DIR, "am", "final.mdl")
    ):
        log("    modelo ya descomprimido: %s" % MODELO_DIR)
        return
    if not os.path.exists(MODELO_ZIP):
        sys.exit(
            "ERROR: no encuentro %s\n"
            "       El modelo grande tiene que estar en la carpeta del proyecto." % MODELO_ZIP
        )
    libre = shutil.disk_usage(RAIZ).free / 1e9
    if libre < 3.0:
        sys.exit(
            "ERROR: hacen falta ~2.5 GB libres para descomprimir el modelo "
            "y solo hay %.1f GB." % libre
        )
    log("    descomprimiendo el modelo (2.3 GB, puede tardar 1-2 minutos)...")
    with zipfile.ZipFile(MODELO_ZIP) as z:
        z.extractall(RAIZ)
    log("    modelo listo.")


# ----------------------------------------------------------------------- audio
def extraer_audio(carpeta_ep, destino):
    if os.path.exists(destino):
        log("    audio ya extraido: %s" % os.path.basename(destino))
        return
    # Busqueda recursiva: el video puede estar en la raiz del episodio o en
    # una subcarpeta (video/, subtitulos/...). Si hay varios, gana el mas grande.
    videos = []
    for base, _, archivos in os.walk(carpeta_ep):
        for f in archivos:
            if f.lower().endswith((".mp4", ".mov", ".mkv", ".avi", ".m4v")):
                ruta = os.path.join(base, f)
                videos.append((os.path.getsize(ruta), ruta))
    if not videos:
        sys.exit("ERROR: no encuentro ningun video en %s (ni en sus subcarpetas)" % carpeta_ep)
    videos.sort(reverse=True)
    video = videos[0][1]
    log("    video: %s  (%.0f MB)" % (os.path.relpath(video, carpeta_ep), videos[0][0] / 1e6))
    if len(videos) > 1:
        log("    (habia %d videos; se eligio el mas grande)" % len(videos))

    if shutil.which("ffmpeg"):
        log("    extrayendo con ffmpeg...")
        subprocess.check_call([
            "ffmpeg", "-y", "-loglevel", "error", "-i", video,
            "-vn", "-ar", "16000", "-ac", "1", destino,
        ])
    elif shutil.which("afconvert"):
        # afconvert viene de fabrica en macOS: no hace falta instalar nada
        log("    ffmpeg no esta instalado; usando afconvert (nativo de macOS)...")
        subprocess.check_call([
            "afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1",
            video, destino,
        ])
    else:
        sys.exit(
            "ERROR: no hay ffmpeg ni afconvert.\n"
            "       Instala ffmpeg con:  brew install ffmpeg"
        )
    log("    audio listo.")


# --------------------------------------------------------------- transcripcion
def transcribir(wav_path, salida):
    from vosk import Model, KaldiRecognizer, SetLogLevel
    SetLogLevel(-1)

    wf = wave.open(wav_path, "rb")
    sr = wf.getframerate()
    total = wf.getnframes() / float(sr)

    palabras, desde = [], 0.0
    if os.path.exists(salida):
        try:
            prev = json.load(open(salida, encoding="utf-8"))
            palabras = prev.get("words", [])
            desde = float(prev.get("done_until", 0.0))
            if desde > 0:
                log("    checkpoint encontrado: retomando desde %.0fs (%d palabras)"
                    % (desde, len(palabras)))
        except Exception:
            palabras, desde = [], 0.0

    if desde >= total - 1:
        log("    ya estaba completa.")
        return palabras, total

    log("    cargando el modelo grande en memoria (~30-60 s)...")
    t0 = time.time()
    modelo = Model(MODELO_DIR)
    log("    modelo cargado en %.0fs. Transcribiendo %.0f minutos de audio..."
        % (time.time() - t0, total / 60))
    log("    (podes cortar con Ctrl-C: se guarda el avance despues de cada tramo)")

    inicio = time.time()
    while desde < total:
        dur = min(TRAMO, total - desde)
        wf.setpos(int(desde * sr))
        rec = KaldiRecognizer(modelo, sr)
        rec.SetWords(True)
        nuevas, leidos, n = [], 0, int(dur * sr)
        while leidos < n:
            datos = wf.readframes(min(4000, n - leidos))
            if not datos:
                break
            leidos += len(datos) // 2
            if rec.AcceptWaveform(datos):
                nuevas += json.loads(rec.Result()).get("result", [])
        nuevas += json.loads(rec.FinalResult()).get("result", [])

        # IMPORTANTE: Vosk reinicia los tiempos en cada tramo -> offset absoluto
        for w in nuevas:
            w["start"] += desde
            w["end"] += desde

        palabras += nuevas
        palabras.sort(key=lambda w: w["start"])
        desde += dur

        json.dump({"words": palabras, "done_until": desde},
                  open(salida, "w", encoding="utf-8"), ensure_ascii=False)

        pct = 100 * desde / total
        transcurrido = time.time() - inicio
        resta = transcurrido / max(pct, 1) * (100 - pct)
        log("    %5.1f%%  |  %5d palabras  |  faltan ~%.0f min"
            % (pct, len(palabras), resta / 60))

    return palabras, total


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    rel = sys.argv[1]
    carpeta_ep = os.path.join(RAIZ, rel)
    if not os.path.isdir(carpeta_ep):
        sys.exit("ERROR: no existe la carpeta %s" % carpeta_ep)

    trabajo = os.path.join(carpeta_ep, "trabajo")
    os.makedirs(trabajo, exist_ok=True)
    salida = os.path.join(trabajo, "transcripcion_vosk.json")
    wav = os.path.join(trabajo, "audio.wav")

    log("=" * 62)
    log("TSS — transcripcion local con el modelo GRANDE de Vosk")
    log("Episodio: %s" % rel)
    log("=" * 62)

    paso(1, "Dependencias")
    asegurar_vosk()
    paso(2, "Modelo")
    asegurar_modelo()
    paso(3, "Audio")
    extraer_audio(carpeta_ep, wav)
    paso(4, "Transcripcion")
    palabras, total = transcribir(wav, salida)
    paso(5, "Listo")

    log("")
    log("=" * 62)
    log("  Palabras reconocidas : %d" % len(palabras))
    log("  Densidad             : %.2f palabras/s" % (len(palabras) / total))
    log("  Archivo generado     : %s" % os.path.join(rel, "trabajo", "transcripcion_vosk.json"))
    log("=" * 62)
    log("")
    log("Podes borrar %s para recuperar 2.3 GB de disco." % os.path.basename(MODELO_DIR))
    log("El audio.wav de trabajo/ tambien se puede borrar.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("\n\nCortado por el usuario. El avance quedo guardado:")
        log("volve a lanzar el mismo comando para continuar donde iba.")
        sys.exit(130)
