#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TSS — Deteccion de actividad de voz a partir del waveform
=========================================================

Que hace
--------
Lee el audio de un episodio y produce un mapa de "aca hay voz / aca no",
con resolucion de 10 ms, que sirve de ayuda para decidir tres cosas:

  1. donde EMPIEZA un subtitulo  -> pegarlo al inicio real del habla
  2. donde TERMINA un subtitulo  -> no cortarlo mientras la voz siga sonando
  3. donde PARTIR un bloque      -> en las pausas reales del actor

Como lo hace
------------
No alcanza con el volumen: si el programa tiene cama musical constante, un
umbral fijo de dB marca la musica como habla. Por eso el detector combina:

  - Energia en la BANDA DE VOZ (300-3400 Hz), que es donde vive el habla.
  - Proporcion de esa banda sobre el total: la musica reparte energia fuera
    de la banda, la voz la concentra dentro. Se exige ratio > 0,50.
  - Umbral ADAPTATIVO: mediana movil de +-10 s en vez de un dB fijo, para que
    la cama musical no lo arrastre.
  - Suavizado: se rellenan huecos < 250 ms (no son pausas, son oclusivas) y se
    descartan islas < 200 ms (no son habla, son golpes).

Parametros
----------
Los valores de abajo son ajustes empiricos, no universales: conviene
verificarlos con audio propio antes de confiar en los cortes.

Uso
---
    python3 voz.py <audio.wav> [salida.json]
"""

import json
import sys
import wave

import numpy as np

# --- parametros ajustables
BANDA = (300, 3400)     # Hz, banda de voz
RATIO_MIN = 0.50        # proporcion minima de energia dentro de la banda
DB_SOBRE_BASE = 2.0     # dB por encima de la mediana movil
VENTANA_BASE = 10.0     # s, semiventana de la mediana movil
RELLENA_HUECO = 0.25    # s, huecos mas cortos que esto no son pausas
ISLA_MINIMA = 0.20      # s, segmentos mas cortos que esto no son habla
PASO = 0.01             # s, resolucion del mapa


def _suavizar(m, fill, minlen):
    m = m.copy()
    i = 0
    while i < len(m):                      # rellenar huecos cortos
        if not m[i]:
            j = i
            while j < len(m) and not m[j]:
                j += 1
            if j - i <= fill and i > 0 and j < len(m):
                m[i:j] = True
            i = j
        else:
            i += 1
    i = 0
    while i < len(m):                      # borrar islas cortas
        if m[i]:
            j = i
            while j < len(m) and m[j]:
                j += 1
            if j - i < minlen:
                m[i:j] = False
            i = j
        else:
            i += 1
    return m


def actividad(wav_path):
    """Devuelve (mascara booleana a 10 ms, lista de segmentos [t0, t1])."""
    w = wave.open(wav_path, "rb")
    sr = w.getframerate()
    if w.getnchannels() != 1 or w.getsampwidth() != 2:
        sys.exit("ERROR: el WAV tiene que ser mono de 16 bits: %s" % wav_path)
    a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)

    N, H = 512, int(sr * PASO)             # ventana 32 ms, paso 10 ms
    n = (len(a) - N) // H
    if n < 1:
        sys.exit("ERROR: el audio es demasiado corto: %s" % wav_path)
    idx = np.arange(N)[None, :] + H * np.arange(n)[:, None]
    S = np.abs(np.fft.rfft(a[idx] * np.hanning(N), axis=1))
    f = np.fft.rfftfreq(N, 1 / sr)

    e = S[:, (f >= BANDA[0]) & (f <= BANDA[1])].sum(1)
    et = S[:, f >= 80].sum(1) + 1e-9
    ratio = e / et
    edb = 20 * np.log10(e + 1e-9)

    k = int(VENTANA_BASE / PASO)
    base = np.repeat(
        np.array([np.median(edb[max(0, i - k):i + k]) for i in range(0, len(edb), 50)]), 50
    )[:len(edb)]

    m = (edb > base + DB_SOBRE_BASE) & (ratio > RATIO_MIN)
    m = _suavizar(m, int(RELLENA_HUECO / PASO), int(ISLA_MINIMA / PASO))

    d = np.diff(m.astype(int))
    on = (np.where(d == 1)[0] + 1) * PASO
    off = (np.where(d == -1)[0] + 1) * PASO
    if m[0]:
        on = np.r_[0.0, on]
    if m[-1]:
        off = np.r_[off, len(m) * PASO]
    segs = [[float(a_), float(b_)] for a_, b_ in zip(on, off) if b_ > a_]
    return m, segs


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    wav = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else "actividad_voz.json"
    m, segs = actividad(wav)
    dur = len(m) * PASO
    json.dump({"paso": PASO, "duracion": dur, "segmentos": segs},
              open(out, "w"), ensure_ascii=False)
    print("audio            : %s (%.1f min)" % (wav, dur / 60))
    print("segmentos de voz : %d" % len(segs))
    print("tiempo con voz   : %.0f%% del episodio" % (100 * m.mean()))
    if segs:
        print("duracion mediana : %.2f s" % np.median([b - a for a, b in segs]))
    print("guardado en      : %s" % out)


if __name__ == "__main__":
    main()
