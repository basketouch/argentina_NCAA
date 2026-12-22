#!/usr/bin/env python3
"""
Refresca las estadísticas de la temporada en jugadores.json.

Cada ficha lleva dos campos que dicen de dónde salen sus números:

    stats_fuente : sidearm | espn | feb | acb | manual
    stats_ref    : la referencia que necesita esa fuente

Uso:
    python3 update_stats.py            # muestra los cambios, NO escribe
    python3 update_stats.py --escribir # aplica los cambios
    python3 update_stats.py --solo "Dylan"   # filtra por nombre
    python3 update_stats.py --temporada 2027 # fuerza otra temporada

La temporada se deduce de la fecha: de agosto en adelante cuenta como la
que empieza, antes como la que termina. Así en marzo de 2027 sigue
consultando la 2026-27, que es la que se está jugando.

Después de escribir hay que ejecutar sync.py para que la web se entere.

Las tres fuentes:

  sidearm  Las universidades con Sidearm publican un PDF acumulado en S3.
           La ref es "<clave-s3>/<carpeta>", p. ej. "unfospreys.com/wbball".
           Ojo: algunas usan su subdominio heredado (wju.sidearmsports.com)
           y Ohio State usa la carpeta "mbb" en vez de "mbball".
           El PDF trae DOS tablas, la general y la de conferencia; solo vale
           la primera, así que nos quedamos con la primera coincidencia.

  espn     API pública. La ref es "<id>/<deporte>".

  feb      Ficha del jugador. La ref es "<idEquipo>/<idJugador>".
           Exige User-Agent de navegador o responde 403. Nos quedamos con
           la fila de Liga Regular, no con las de Copa.

  acb      Ficha de jugador de acb.com. La ref es el id.
"""
import csv, datetime, json, re, subprocess, sys, tempfile, time, unicodedata, urllib.request, urllib.error
from pathlib import Path

BASE = Path(__file__).resolve().parent


def temporada_en_curso(hoy=None):
    """Año de inicio de la temporada que se está jugando.

    Las ligas van de otoño a primavera, así que el año natural no sirve: en
    marzo de 2027 seguimos en la temporada 2026-27. El corte está en agosto,
    cuando se publican los rosters nuevos y las fuentes empiezan a servir la
    temporada siguiente.
    """
    hoy = hoy or datetime.date.today()
    return hoy.year if hoy.month >= 8 else hoy.year - 1


# Se calculan al arrancar y pueden forzarse con --temporada
TEMPORADA   = str(temporada_en_curso())        # año de inicio, el de los PDF de Sidearm
ANIO_CIERRE = str(int(TEMPORADA) + 1)          # año de cierre, el que usa ESPN
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def baja(url, binario=False, intentos=3):
    """Reintenta ante cortes puntuales, que los hay al encadenar descargas."""
    for n in range(intentos):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read() if binario else r.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError:
            raise                      # 403 y 404 no se arreglan reintentando
        except Exception:
            if n == intentos - 1:
                raise
            time.sleep(1.5 * (n + 1))


def sin_tildes(t):
    """Los rosters estadounidenses escriben Lopez y Rodriguez, sin tilde."""
    return "".join(c for c in unicodedata.normalize("NFD", t)
                   if unicodedata.category(c) != "Mn")


def apellido(nombre):
    """Los rosters listan "Apellido, Nombre"; nos basta el último apellido."""
    partes = nombre.replace(".", "").split()
    return sin_tildes(partes[-1] if partes else nombre).lower()


# ---------------------------------------------------------------- sidearm

def de_sidearm(ref, nombre):
    clave, carpeta = ref.split("/")
    url = (f"https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/"
           f"{clave}/stats/{carpeta}/{TEMPORADA}/pdf/cume.pdf")
    pdf = baja(url, binario=True)
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(pdf)
        tmp = f.name
    texto = subprocess.run(["pdftotext", "-layout", tmp, "-"],
                           capture_output=True, text=True).stdout
    Path(tmp).unlink(missing_ok=True)

    ape = apellido(nombre)
    for linea in texto.splitlines():
        if ape not in sin_tildes(linea).lower():
            continue
        t = linea.split()
        # Estructura fija de Sidearm, contando DESDE EL FINAL porque el nombre
        # ocupa un número variable de columnas:
        #   ... OFF DEF TOT AVGreb PF DQ AST TO BLK STL PTS AVGpts
        #        -12 -11 -10   -9  -8 -7  -6  -5  -4  -3  -2    -1
        if len(t) < 14:
            continue
        gp = next((x for x in t if re.fullmatch(r"\d+-\d+", x)), None)
        if not gp:
            continue
        try:
            partidos = int(gp.split("-")[0])
            pts  = float(t[-1])          # media de puntos, ya calculada
            reb  = float(t[-9])          # media de rebotes, ya calculada
            ast  = float(t[-6]) / partidos if partidos else None   # asistencias: total
        except (ValueError, ZeroDivisionError):
            continue
        # La primera coincidencia es la tabla general; la segunda sería
        # "Conference Games Only", que no queremos
        return {"partidos": partidos, "pts": pts, "reb": reb, "ast": ast}
    return None


# ------------------------------------------------------------------- espn

def de_espn(ref, nombre):
    ident, deporte = ref.split("/")
    url = (f"https://site.web.api.espn.com/apis/common/v3/sports/basketball/"
           f"{deporte}/athletes/{ident}/stats")
    datos = json.loads(baja(url))
    # Ojo: los nombres de las columnas están en la CATEGORÍA, no en cada registro,
    # y ESPN numera la temporada por su año de cierre (2026-27 es year 2027)
    for cat in datos.get("categories", []):
        if cat.get("name") != "averages":
            continue
        nombres = cat.get("names", [])
        for st in cat.get("statistics", []):
            if str(st.get("season", {}).get("year", "")) != ANIO_CIERRE:
                continue
            vals = dict(zip(nombres, st.get("stats", [])))
            def num(clave):
                v = vals.get(clave)
                try: return float(v)
                except (TypeError, ValueError): return None
            pj = num("gamesPlayed")
            if pj is None:
                continue
            return {"partidos": int(pj), "pts": num("avgPoints"),
                    "reb": num("avgRebounds"), "ast": num("avgAssists")}
    return None


# -------------------------------------------------------------------- feb

def de_feb(ref, nombre):
    url = f"https://baloncestoenvivo.feb.es/jugador/{ref}"
    html = baja(url)
    # La ficha trae DOS tablas con la misma estructura de 20 columnas: primero
    # las medias por partido y después los totales. Nos quedamos con la primera
    # fila "LR" (Liga Regular), que es la de medias; "PO" es playoff y la fila
    # sin fase es el acumulado de todas.
    #   0 FASE · 1 Part · 2 MIN · 3 PT · ... · 10 RT · 11 AS
    for fila in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        celdas = [re.sub(r"<[^>]+>", "", c).strip().replace("&nbsp;", "")
                  for c in re.findall(r"<td[^>]*>(.*?)</td>", fila, re.S)]
        if len(celdas) < 12 or celdas[0] != "LR":
            continue
        def num(i):
            try:
                return float(celdas[i].replace(",", "."))   # la FEB usa coma decimal
            except (ValueError, IndexError):
                return None
        pj = num(1)
        if pj is None:
            continue
        return {"partidos": int(pj), "pts": num(3), "reb": num(10), "ast": num(11)}
    return None


# -------------------------------------------------------------- histórico

HIST = "historico.csv"
HIST_COLS = ["fecha", "nombre", "partidos", "pts", "reb", "ast", "institucion", "division"]


def lee_historico():
    ruta = BASE / HIST
    if not ruta.exists():
        return []
    with ruta.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def registra_historico(data, cuando=None):
    """Guarda una instantánea de las cifras. Una por día como mucho, para que
    ejecutar el script varias veces en una tarde no infle el fichero."""
    fecha = cuando or datetime.date.today().isoformat()
    filas = lee_historico()
    if any(f["fecha"] == fecha for f in filas):
        filas = [f for f in filas if f["fecha"] != fecha]      # se reemplaza la del día

    nuevas = [{"fecha": fecha, "nombre": p["nombre"],
               "partidos": p.get("partidos", ""), "pts": p.get("pts", ""),
               "reb": p.get("reb", ""), "ast": p.get("ast", ""),
               "institucion": p.get("institucion", ""), "division": p.get("division", "")}
              for p in data if p.get("pts") or p.get("partidos")]

    todas = sorted(filas + nuevas, key=lambda f: (f["fecha"], f["nombre"]))
    with (BASE / HIST).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HIST_COLS, delimiter=";")
        w.writeheader()
        w.writerows(todas)
    return len(nuevas)


def avisos_por_estancamiento(data, dias=21):
    """Quien lleva semanas sin sumar partidos suele haberse lesionado, haber
    cambiado de club o haber dejado el equipo. El script no puede saber cuál,
    pero sí señalar que algo pasa."""
    filas = lee_historico()
    if not filas:
        return []
    hoy = datetime.date.today()
    por_jugador = {}
    for f in filas:
        por_jugador.setdefault(f["nombre"], []).append(f)

    avisos = []
    for p in data:
        h = sorted(por_jugador.get(p["nombre"], []), key=lambda f: f["fecha"])
        if len(h) < 2:
            continue
        actual = str(p.get("partidos", "") or "")
        # Primera instantánea con el mismo número de partidos que ahora
        iguales = [f for f in h if f["partidos"] == actual]
        if not iguales or not actual or actual == "0":
            continue
        desde = datetime.date.fromisoformat(iguales[0]["fecha"])
        pasados = (hoy - desde).days
        if pasados >= dias:
            avisos.append((p["nombre"], actual, pasados))
        # Un cambio de club deja las cifras viejas apuntando a otro sitio.
        # Se compara con la última instantánea ANTERIOR a hoy: la de hoy ya
        # llevaría el club nuevo y nunca detectaría nada.
        previas = [f for f in h if f["fecha"] != hoy.isoformat() and f["institucion"]]
        if previas and previas[-1]["institucion"] != p.get("institucion", ""):
            avisos.append((p["nombre"],
                           f"cambió de club: {previas[-1]['institucion']} -> {p.get('institucion')}", 0))
    return avisos


# ------------------------------------------------------------------ motor

FUENTES = {"sidearm": de_sidearm, "espn": de_espn, "feb": de_feb}


def main():
    global TEMPORADA, ANIO_CIERRE
    escribir = "--escribir" in sys.argv

    # Por si hace falta consultar otra temporada, propia o pasada
    if "--temporada" in sys.argv:
        TEMPORADA = sys.argv[sys.argv.index("--temporada") + 1]
        ANIO_CIERRE = str(int(TEMPORADA) + 1)

    solo = None
    if "--solo" in sys.argv:
        solo = sys.argv[sys.argv.index("--solo") + 1].lower()

    data = json.loads((BASE / "jugadores.json").read_text(encoding="utf-8"))
    cambios, fallos, saltados, sin_debutar = [], [], 0, []

    for p in data:
        if solo and solo not in p["nombre"].lower():
            continue
        fuente, ref = p.get("stats_fuente", ""), p.get("stats_ref", "")
        if fuente not in FUENTES or not ref:
            saltados += 1
            continue
        try:
            nuevo = FUENTES[fuente](ref, p["nombre"])
        except Exception as e:
            fallos.append((p["nombre"], f"{type(e).__name__}: {e}"))
            continue
        if not nuevo:
            # Quien no ha debutado no sale en la tabla de estadísticas:
            # es lo esperado, no un fallo de lectura
            if str(p.get("partidos", "")) == "0":
                sin_debutar.append(p["nombre"])
            else:
                fallos.append((p["nombre"], "no se encontró su fila en la fuente"))
            continue
        nuevo.pop("_linea", None); nuevo.pop("_celdas", None)
        for campo, valor in nuevo.items():
            if valor is None:
                continue
            texto = str(int(valor)) if campo == "partidos" else f"{valor:.1f}"
            if str(p.get(campo, "")) != texto:
                cambios.append((p["nombre"], campo, p.get(campo, "—"), texto))
                if escribir:
                    p[campo] = texto

    # Que conste siempre: si el año se calculara mal, los datos saldrían de
    # otra temporada sin que nada lo advirtiera
    print(f"\nTemporada {TEMPORADA}-{ANIO_CIERRE[-2:]}"
          f"{'  (forzada)' if '--temporada' in sys.argv else ''}")
    print(f"{'APLICADOS' if escribir else 'EN PRUEBA (no se ha escrito nada)'}\n")
    if cambios:
        for n, c, viejo, nuevo in cambios:
            print(f"  {n:24} {c:9} {viejo:>7} -> {nuevo}")
    else:
        print("  Sin cambios: las cifras ya estaban al día.")
    if fallos:
        print(f"\n  No se pudieron leer ({len(fallos)}):")
        for n, e in fallos:
            print(f"    {n:24} {e}")
    if sin_debutar:
        print(f"\n  Aún sin debutar, correcto que no tengan cifras: {', '.join(sin_debutar)}")
    if saltados:
        print(f"\n  Se actualizan a mano (prospectos, fuentes sin automatizar): {saltados}")

    avisos = avisos_por_estancamiento(data)
    if avisos:
        print("\n  ATENCION, conviene comprobar a mano:")
        for nombre, dato, dias in avisos:
            if dias:
                print(f"    {nombre:24} sigue con {dato} partidos desde hace {dias} dias")
            else:
                print(f"    {nombre:24} {dato}")

    if escribir:
        if cambios:
            (BASE / "jugadores.json").write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        n = registra_historico(data)
        print(f"\nInstantanea guardada en {HIST} ({n} jugadores).")
        if cambios:
            print("jugadores.json actualizado. Ejecuta ahora:  python3 sync.py")


if __name__ == "__main__":
    main()
