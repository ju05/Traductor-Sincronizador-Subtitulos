#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TSS — Normalizador de marcas RTL en subtitulos hebreos
======================================================

EL PROBLEMA QUE RESUELVE
------------------------
La puntuacion final (. , ! ? : ;) aparece al PRINCIPIO de la frase en pantalla
en vez de al final.

Por que pasa: la puntuacion es un caracter "neutro" para el algoritmo bidi de
Unicode. Un neutro al final de la linea toma la direccion BASE del parrafo. Si
el reproductor usa direccion base LTR — y muchisimos lo hacen — ese punto o
signo de pregunta salta al extremo derecho, que en lectura hebrea es el
comienzo de la frase.

Poner un RLM (U+200F) solo al INICIO de la linea NO alcanza: eso funciona
unicamente en reproductores que deciden la direccion por el "primer caracter
fuerte". La solucion robusta es encerrar la linea entre dos RLM. Con un RLM
despues de la puntuacion, el neutro queda entre dos caracteres fuertes RTL,
se resuelve como RTL y se queda en el extremo izquierdo = final de la frase.

Este script impone un RLM al principio Y al final de cada linea de texto.

USO
---
    python3 fix_rtl.py <archivo.srt> [...]     corrige los archivos
    python3 fix_rtl.py --check <archivo.srt>   solo verifica (no escribe)

Con --check devuelve codigo de salida 1 si encuentra alguna linea mal, para
poder usarlo como control bloqueante antes de entregar un episodio.

Es idempotente: correrlo dos veces da el mismo resultado.
"""

import re
import sys

RLM = "\u200f"          # RIGHT-TO-LEFT MARK
MARCAS = "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
HEBREO = re.compile("[\u0590-\u05ff]")
TIEMPO = re.compile(r"^\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}$")


def normalizar(linea):
    """Deja la linea como  RLM + texto + RLM  (idempotente)."""
    limpio = linea.strip(MARCAS).strip()
    limpio = limpio.strip(MARCAS).strip()      # por si habia marcas anidadas
    if not limpio:
        return linea
    return RLM + limpio + RLM


def procesar(ruta, solo_check=False):
    with open(ruta, encoding="utf-8") as f:
        bloques = f.read().replace("\r\n", "\n").strip().split("\n\n")

    total = malas = 0
    salida = []
    for bloque in bloques:
        lineas = bloque.split("\n")
        # un bloque SRT valido es: numero / timecode / 1-2 lineas de texto
        if len(lineas) >= 3 and TIEMPO.match(lineas[1].strip()):
            cabecera, texto = lineas[:2], lineas[2:]
            nuevas = []
            for l in texto:
                if not l.strip(MARCAS).strip():
                    nuevas.append(l)
                    continue
                total += 1
                n = normalizar(l)
                if n != l:
                    malas += 1
                nuevas.append(n)
            salida.append("\n".join(cabecera + nuevas))
        else:
            salida.append(bloque)

    if not solo_check and malas:
        with open(ruta, "w", encoding="utf-8") as f:
            f.write("\n\n".join(salida) + "\n")
    return total, malas


def auditar(ruta):
    """Cuenta el estado real del archivo, sin tocarlo."""
    with open(ruta, encoding="utf-8") as f:
        bloques = f.read().strip().split("\n\n")
    ls = []
    for b in bloques:
        L = b.split("\n")
        if len(L) >= 3 and TIEMPO.match(L[1].strip()):
            ls += [x for x in L[2:] if x.strip(MARCAS).strip()]
    ini = sum(1 for l in ls if l.startswith(RLM))
    fin = sum(1 for l in ls if l.endswith(RLM))
    pun = [l for l in ls if l.strip(MARCAS).rstrip() and l.strip(MARCAS).rstrip()[-1] in ".,!?:;"]
    pun_mal = sum(1 for l in pun if not l.endswith(RLM))
    heb = sum(1 for l in ls if HEBREO.search(l))
    return dict(lineas=len(ls), heb=heb, ini=ini, fin=fin,
                pun=len(pun), pun_mal=pun_mal)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check = "--check" in sys.argv
    if not args:
        print(__doc__)
        sys.exit(2)

    problemas = 0
    for ruta in args:
        a = auditar(ruta)
        total, malas = procesar(ruta, solo_check=check)
        d = auditar(ruta)
        print("\n%s" % ruta)
        print("  lineas de texto      : %d  (con hebreo: %d)" % (a["lineas"], a["heb"]))
        print("  ANTES  inicio/fin RLM: %d / %d" % (a["ini"], a["fin"]))
        print("  lineas que terminan en puntuacion sin RLM: %d" % a["pun_mal"])
        if check:
            if malas:
                print("  RESULTADO: %d lineas MAL — hay que correr el script sin --check" % malas)
                problemas += malas
            else:
                print("  RESULTADO: OK")
        else:
            print("  DESPUES inicio/fin RLM: %d / %d" % (d["ini"], d["fin"]))
            print("  corregidas: %d" % malas)
            if d["ini"] != d["lineas"] or d["fin"] != d["lineas"]:
                print("  ATENCION: quedaron lineas sin normalizar")
                problemas += 1

    if check and problemas:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
