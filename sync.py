#!/usr/bin/env python3
"""
Vuelca jugadores.json dentro de index.html.

La web lee los datos de jugadores.json, pero lleva además una copia embebida
(FALLBACK_DATA) para seguir funcionando si el fetch falla. Este script
regenera esa copia, así que hay que ejecutarlo SIEMPRE después de tocar el
JSON; si no, la web seguirá mostrando los datos viejos cuando el fetch no
responda.

Actualiza también el número de jugadores y la fecha de la cabecera.

    python3 sync.py
"""
import json, re, sys, datetime
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent

# El orden importa: es el que consume el .map() del FALLBACK_DATA
FIELDS = ["nombre", "genero", "pais", "tier", "anio", "nacimiento", "posicion",
          "origen", "club_arg", "institucion", "division", "partidos", "pts",
          "reb", "ast", "lesion", "pj_ant", "pts_ant", "reb_ant", "ast_ant",
          "equipo_ant", "liga_ant", "estado", "fecha", "fuente", "notas"]

data = json.loads((BASE / "jugadores.json").read_text(encoding="utf-8"))

rows = []
for p in data:
    vals = [str(p.get(k, "")).replace("\\", "\\\\").replace('"', '\\"') for k in FIELDS]
    rows.append('["' + '","'.join(vals) + '"]')

block = ("const FALLBACK_DATA = [\n" + ",\n".join(rows) + "\n].map(r => ({\n"
         "  nombre:r[0], genero:r[1], pais:r[2], tier:r[3], anio:r[4], nacimiento:r[5], posicion:r[6],\n"
         "  origen:r[7], club_arg:r[8], institucion:r[9], division:r[10], partidos:r[11],\n"
         "  pts:r[12], reb:r[13], ast:r[14], lesion:r[15], pj_ant:r[16], pts_ant:r[17],\n"
         "  reb_ant:r[18], ast_ant:r[19], equipo_ant:r[20], liga_ant:r[21],\n"
         "  estado:r[22], fecha:r[23], fuente:r[24], notas:r[25]\n}));")

html_path = BASE / "index.html"
html = html_path.read_text(encoding="utf-8")

html, n = re.subn(r'const FALLBACK_DATA = \[.*?\]\.map\(r => \(\{.*?\}\)\);',
                  lambda _: block, html, flags=re.DOTALL)
if n != 1:
    sys.exit(f"ERROR: se encontraron {n} bloques FALLBACK_DATA, se esperaba 1. No se ha tocado nada.")

html = re.sub(r'\d+ jugadores', f'{len(data)} jugadores', html)
html = re.sub(r'Actualizado el \d{2}/\d{2}/\d{4}',
              'Actualizado el ' + datetime.date.today().strftime('%d/%m/%Y'), html)

html_path.write_text(html, encoding="utf-8")

print(f"index.html actualizado con {len(data)} jugadores")
print("  País:      ", dict(Counter(p["pais"] for p in data)))
print("  Nivel:     ", dict(Counter(p["tier"] for p in data)))
print(f"  Con stats:  {sum(1 for p in data if p.get('pts'))}"
      f"  ·  Lesionados: {sum(1 for p in data if p.get('lesion'))}")
