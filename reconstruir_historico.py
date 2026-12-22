#!/usr/bin/env python3
"""
Reconstruye historico.csv a partir de las versiones de jugadores.json en git.

Cada commit que tocó el JSON es una instantánea con fecha, así que el pasado
ya estaba guardado: solo había que extraerlo. Se ejecuta una vez; a partir de
ahí el histórico lo mantiene update_stats.py en cada pasada.

    python3 reconstruir_historico.py            # muestra lo que haría
    python3 reconstruir_historico.py --escribir
"""
import csv, json, subprocess, sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
HIST = BASE / "historico.csv"
COLS = ["fecha", "nombre", "partidos", "pts", "reb", "ast", "institucion", "division"]


def git(*args):
    return subprocess.run(["git", "-C", str(BASE), *args],
                          capture_output=True, text=True).stdout


def main():
    escribir = "--escribir" in sys.argv

    # Un commit por línea, del más antiguo al más reciente
    log = git("log", "--follow", "--reverse", "--format=%H %ad",
              "--date=short", "--", "jugadores.json").strip().splitlines()
    if not log:
        sys.exit("No hay historial de jugadores.json en git.")

    filas, por_dia, saltados = [], {}, 0
    for linea in log:
        commit, fecha = linea.split()
        crudo = git("show", f"{commit}:jugadores.json")
        if not crudo.strip():
            continue
        try:
            data = json.loads(crudo)
        except json.JSONDecodeError:
            saltados += 1
            continue
        # Varios commits el mismo día: vale el último, que es el estado final
        por_dia[fecha] = data

    for fecha, data in sorted(por_dia.items()):
        for p in data:
            # Las instantáneas sin estadísticas no aportan nada al histórico
            if not (p.get("pts") or p.get("partidos")):
                continue
            filas.append({"fecha": fecha, "nombre": p.get("nombre", ""),
                          "partidos": p.get("partidos", ""), "pts": p.get("pts", ""),
                          "reb": p.get("reb", ""), "ast": p.get("ast", ""),
                          "institucion": p.get("institucion", ""),
                          "division": p.get("division", "")})

    print(f"Commits con jugadores.json: {len(log)}")
    print(f"Días distintos con datos:   {len(por_dia)}")
    print(f"Filas de histórico:         {len(filas)}")
    if saltados:
        print(f"Versiones ilegibles:        {saltados}")

    if por_dia:
        fechas = sorted(por_dia)
        print(f"Rango: {fechas[0]} a {fechas[-1]}")
        for f in fechas:
            n = sum(1 for x in filas if x["fecha"] == f)
            print(f"   {f}  {n:3} jugadores con cifras")

    if not escribir:
        print("\nEn prueba: no se ha escrito nada. Añade --escribir para generarlo.")
        return

    with HIST.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, delimiter=";")
        w.writeheader()
        w.writerows(filas)
    print(f"\n{HIST.name} generado con {len(filas)} filas.")


if __name__ == "__main__":
    main()
