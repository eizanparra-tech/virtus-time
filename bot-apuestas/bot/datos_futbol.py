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
    return q if min(q.values()) > 1 else None


def _par(f, x):
    try:
        return float(f["H" + x]), float(f["A" + x])
    except (KeyError, TypeError, ValueError):
        return None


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
