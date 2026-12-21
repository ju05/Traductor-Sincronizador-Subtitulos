#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
revision_lexica.py — chequeo automático de una traduccion ES-HE.

Compara dialogos_es.txt con dialogos_he.txt y reporta los problemas que se
pueden detectar por texto: exceso de palabras, signos prohibidos, lista negra
lexica, repeticiones internas y lineas fuera del limite de caracteres.

NO reemplaza la revision humana: los errores de tipo (literal) y (registro)
—falsos amigos, calcos, idiolecto— no se detectan asi.

Uso:
    python3 revision_lexica.py <ruta a subtitulos/>
    python3 revision_lexica.py <dialogos_es.txt> <dialogos_he.txt>

Las reglas (limites, palabras a revisar, calcos) se leen de
config/rules.example.json, o de otro archivo con --rules <reglas.json>.
"""

import sys
import os
import json
import re
import unicodedata

REGLAS_POR_DEFECTO = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "config", "rules.example.json")


def palabras(texto):
    texto = re.sub(r'[¡!¿?.,:;"“”…()\[\]\-–—/]', ' ', texto)
    return [p for p in texto.split() if p]


def leer_bloques(ruta):
    with open(ruta, encoding="utf-8") as fh:
        crudo = fh.read()
    crudo = crudo.replace("\r\n", "\n")
    bloques = [b.strip() for b in re.split(r"\n\s*\n", crudo) if b.strip()]
    return bloques


def sin_marcas_invisibles(texto):
    """Devuelve las marcas de formato invisibles (RLM, LRM, etc.)."""
    malas = [c for c in texto if unicodedata.category(c) == "Cf"]
    return malas


def cargar_reglas(ruta):
    with open(ruta, encoding="utf-8") as fh:
        return json.load(fh)["text"]


def revisar(ruta_es, ruta_he, reglas):
    RATIO_MIN, RATIO_MAX = reglas["ratio_min"], reglas["ratio_max"]
    MAX_CHARS = reglas["max_chars_per_line"]
    PUNTOS_POR_SUB = reglas["max_ellipsis_per_block"]
    LISTA_NEGRA = reglas["review_words"]
    LISTA_NEGRA_INICIAL = reglas["review_words_initial"]
    CALCOS = reglas["calques"]
    PROHIBE_EXCLAMACION = not reglas["allow_exclamation"]
    PROHIBE_MARCAS = reglas["direction_marks"] == "forbid"

    es = leer_bloques(ruta_es)
    he = leer_bloques(ruta_he)

    print("=" * 78)
    print("REVISION LEXICA")
    print("=" * 78)

    # --- correspondencia estructural -----------------------------------------
    if len(es) != len(he):
        print(f"\n[!] BLOQUES NO COINCIDEN: ES {len(es)} / HE {len(he)}")
        print("    Corregir esto antes de seguir: el resto del informe no es fiable.")
    else:
        print(f"\nBloques: {len(es)} en ambos archivos  OK")

    n = min(len(es), len(he))

    # --- ratio global y por bloque -------------------------------------------
    tot_es = sum(len(palabras(b)) for b in es)
    tot_he = sum(len(palabras(b)) for b in he)
    ratio = tot_he / tot_es if tot_es else 0
    print(f"\nRATIO DE PALABRAS HE/ES")
    print(f"  global: {ratio:.3f}   (rango configurado {RATIO_MIN}-{RATIO_MAX})")
    if ratio > RATIO_MAX:
        print(f"  [!] por encima del maximo: falta poda")
    elif ratio < RATIO_MIN:
        print(f"  [!] por debajo del minimo: revisar si se perdio contenido")
    else:
        print("  OK")

    largos = []
    for i in range(n):
        pe, ph = len(palabras(es[i])), len(palabras(he[i]))
        if pe >= 6 and ph / pe > 0.90:
            largos.append((i + 1, pe, ph, ph / pe))
    if largos:
        print(f"\n  Bloques individualmente largos (>0.90 y >=6 palabras): {len(largos)}")
        for num, pe, ph, r in largos[:25]:
            print(f"    bloque {num:4}  ES {pe:3} → HE {ph:3}  ({r:.2f})")
        if len(largos) > 25:
            print(f"    ... y {len(largos)-25} mas")

    # --- signos ----------------------------------------------
    exclam = sum(b.count("!") for b in he)
    dobles = sum(len(re.findall(r"!!|\?\?|\?!|!\?", b)) for b in he)
    puntos = sum(b.count("…") + len(re.findall(r"\.\.\.", b)) for b in he)
    aperturas = sum(b.count("¿") + b.count("¡") for b in he)
    print(f"\nPUNTUACION")
    print(f"  '!' : {exclam}"
          + ("   [!]" if exclam and PROHIBE_EXCLAMACION else "   OK"))
    print(f"  signos dobles (!!, ??, ?!): {dobles}"
          + ("   [!]" if dobles else "   OK"))
    techo = PUNTOS_POR_SUB * n
    print(f"  '...' : {puntos}   (techo orientativo {techo:.0f} = {PUNTOS_POR_SUB}/bloque)"
          + ("   [!]" if puntos > techo else "   OK"))
    print(f"  aperturas espanolas (¿ ¡): {aperturas}"
          + ("   [!]" if aperturas else "   OK"))
    if exclam and PROHIBE_EXCLAMACION:
        for i in range(n):
            if "!" in he[i]:
                print(f"    bloque {i+1}: {he[i][:60]}")

    # --- lista negra ---------------------------------------------------------
    print(f"\nPALABRAS A REVISAR")
    hallazgos = 0
    for i in range(n):
        toks = palabras(he[i])
        marcas = [t for t in toks if t in LISTA_NEGRA]
        if toks and toks[0] in LISTA_NEGRA_INICIAL:
            marcas.append(f"{toks[0]} (inicial)")
        if marcas:
            hallazgos += 1
            print(f"  bloque {i+1:4}: {', '.join(marcas)}")
    if not hallazgos:
        print("  ninguno  OK")
    else:
        print(f"  → {hallazgos} bloques. Regla: si la frase se sostiene sin la palabra, se quita.")

    # --- calcos --------------------------------------------------------------
    print(f"\nCALCOS A REVISAR")
    hay = False
    for i in range(n):
        for patron, motivo in CALCOS.items():
            if patron in he[i]:
                hay = True
                print(f"  bloque {i+1:4}: '{patron}' — {motivo}")
    if not hay:
        print("  ninguno  OK")

    # --- repeticiones internas ------------------------------
    print(f"\nREPETICIONES DENTRO DEL BLOQUE")
    hay = False
    for i in range(n):
        toks = [t for t in palabras(he[i]) if len(t) > 2]
        vistas = {}
        for t in toks:
            vistas[t] = vistas.get(t, 0) + 1
        reps = [t for t, c in vistas.items() if c > 1]
        if reps:
            hay = True
            print(f"  bloque {i+1:4}: {', '.join(reps)}")
    if not hay:
        print("  ninguna  OK")

    # --- limite de caracteres ------------------------------------------------
    print(f"\nLIMITE DE {MAX_CHARS} CARACTERES POR LINEA")
    hay = False
    for i in range(n):
        for j, linea in enumerate(he[i].split("\n")):
            if len(linea) > MAX_CHARS:
                hay = True
                print(f"  bloque {i+1:4} linea {j+1}: {len(linea)} chars — {linea[:40]}")
    if not hay:
        print("  ninguna excedida  OK")

    # --- lineas por bloque (deben ser pares) -----------------------
    impares = [i + 1 for i in range(n)
               if len(he[i].split("\n")) > 2 and len(he[i].split("\n")) % 2]
    if impares:
        print(f"\n[!] BLOQUES CON NUMERO IMPAR DE LINEAS (>2): {impares}")
        print("    Cada par de lineas se convierte en un subtitulo al armar el SRT.")

    # --- marcas invisibles ---------------------------------------------------
    invisibles = []
    for i in range(n):
        if sin_marcas_invisibles(he[i]):
            invisibles.append(i + 1)
    if invisibles and PROHIBE_MARCAS:
        print(f"\n[!] MARCAS INVISIBLES DE FORMATO en bloques {invisibles[:20]}")
        print("    El texto va sin marcas; fix_rtl.py las agrega despues, en el SRT.")

    print("\n" + "=" * 78)
    print("Los errores (literal) y (registro) NO se detectan aca.")
    print("=" * 78)


def main():
    args = sys.argv[1:]
    ruta_reglas = REGLAS_POR_DEFECTO
    if "--rules" in args:
        i = args.index("--rules")
        if i + 1 >= len(args):
            print(__doc__)
            sys.exit(1)
        ruta_reglas = args[i + 1]
        del args[i:i + 2]
    if len(args) == 1 and os.path.isdir(args[0]):
        ruta_es = os.path.join(args[0], "dialogos_es.txt")
        ruta_he = os.path.join(args[0], "dialogos_he.txt")
    elif len(args) == 2:
        ruta_es, ruta_he = args
    else:
        print(__doc__)
        sys.exit(1)

    for ruta in (ruta_es, ruta_he):
        if not os.path.isfile(ruta):
            print(f"No encuentro el archivo: {ruta}")
            sys.exit(1)

    revisar(ruta_es, ruta_he, cargar_reglas(ruta_reglas))


if __name__ == "__main__":
    main()
