"""Lee los CSV de football-data.co.uk (resultados, cuotas de Bet365 y proximos partidos)."""
import csv
import glob
import os
from collections import defaultdict
from datetime import datetime


def _cuotas(f, columnas):
    try:
        q = {k: float(f[c]) for k, c in columnas.items()}
    except (KeyError, TypeError, ValueError):
        return None
    # Descarta cuotas defectuosas: ninguna casa publica un mercado que sume menos del 97 %.
    return q if min(q.values()) > 1 and sum(1 / c for c in q.values()) >= 0.97 else None


def _par(f, x):
    try:
        return float(f["H" + x]), float(f["A" + x])
    except (KeyError, TypeError, ValueError):
        return None


def _mercados(f):
    """[(cuotas Bet365, cuotas medias de las casas)] con claves de analisis_futbol."""
    grupos = [{"1": "H", "X": "D", "2": "A"}, {"+2.5": ">2.5", "-2.5": "<2.5"}]
    try:
        h = float(f["AHh"])
    except (KeyError, TypeError, ValueError):
        h = None
    if h in (-1.5, 1.5):  # el resto de lineas pueden devolver la apuesta o repiten el 1X2
        grupos.append({f"L handicap {h:+}": "AHH", f"V handicap {-h:+}": "AHA"})
    pares = [[_cuotas(f, {k: casa + c for k, c in g.items()}) for casa in ("B365", "Avg")]
             for g in grupos]
    return [(a, b) for a, b in pares if a and b]


def leer(ruta):
    """Filas con fecha, equipos, resultado (o None) y cuotas de Bet365."""
    with open(ruta, encoding="utf-8-sig", errors="replace", newline="") as fh:
        for f in csv.DictReader(fh):
            if not f.get("HomeTeam") or not f.get("Date"):
                continue
            anio = "%Y" if len(f["Date"]) == 10 else "%y"
            jugado = f.get("FTHG") not in (None, "") and f.get("FTAG") not in (None, "")
            yield {
                "liga": f["Div"], "hora": f.get("Time") or "",
                "fecha": datetime.strptime(f["Date"], f"%d/%m/{anio}").date(),
                "local": f["HomeTeam"], "visitante": f["AwayTeam"],
                "goles": (int(f["FTHG"]), int(f["FTAG"])) if jugado else None,
                "S": _par(f, "S"), "ST": _par(f, "ST"), "C": _par(f, "C"), "Y": _par(f, "Y"),
                "mercados": _mercados(f),
                "1x2": _cuotas(f, {"1": "B365H", "X": "B365D", "2": "B365A"}),
                "goles25": _cuotas(f, {"+2.5": "B365>2.5", "-2.5": "B365<2.5"}),
            }


def historico(carpeta):
    ligas = defaultdict(list)
    for r in sorted(glob.glob(os.path.join(carpeta, "*.csv"))):
        for f in leer(r):
            if f["goles"]:
                ligas[f["liga"]].append(f)
    for v in ligas.values():
        v.sort(key=lambda f: f["fecha"])
    return dict(ligas)
