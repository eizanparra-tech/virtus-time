"""Examen de la seleccion diaria de futbol (equipos): python -m bot.validar

Repite el pasado semana a semana usando solo partidos anteriores. Necesita haber
ejecutado antes `python -m bot`, que descarga el historico.
"""
import os
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta

from .__main__ import CUOTA_MINIMA, P_LINEAS, P_MIN, RAIZ, suelo
from .analisis_futbol import AnalisisLiga, acierta
from .datos_futbol import historico
from .seleccion import bien_pagadas, dificil, mismo_partido, por_partido, segura, simples

DESDE = date(2025, 8, 1)


def liga(datos):
    nombre, filas = datos
    out, d = [], DESDE
    while filas and d <= filas[-1]["fecha"]:
        semana = [f for f in filas if d <= f["fecha"] < d + timedelta(7)]
        m = AnalisisLiga(filas, d) if semana else None
        for f in semana:
            q = {**(f["1x2"] or {}), **(f["goles25"] or {})}
            for k, p in m.opciones(f["local"], f["visitante"], P_LINEAS):
                ok = acierta(k, f)
                if ok is not None and p >= P_MIN:
                    out.append({"fecha": f["fecha"], "partido": (nombre, f["local"], f["visitante"]),
                                "deporte": "Futbol", "grupo": (nombre, f["fecha"]), "fuente": "fd", "familia": k[0], "p": p, "ok": ok,
                                "cuota": q.get(k[1]) if k[0] == "goles" else None})
        d += timedelta(7)
    return out


def main():
    dias = defaultdict(list)
    with ProcessPoolExecutor() as ex:
        for r in ex.map(liga, historico(os.path.join(RAIZ, "futbol")).items()):
            for x in r:
                dias[x["fecha"]].append(x)
    todas = [x for v in dias.values() for x in v]
    print(f"{len(dias)} dias, {len(todas)} apuestas posibles")

    def linea(nombre, xs):
        if xs:
            print(f"{nombre}: {len(xs)}, previsto {sum(p for p, _ in xs) / len(xs):.1%}, "
                  f"acierto real {sum(ok for _, ok in xs) / len(xs):.1%}")
    for c in (CUOTA_MINIMA, 1.25, 1.5):
        linea(f"Simples cuota >= {c}", [(x["p"], x["ok"]) for v in dias.values()
                                        for x in simples(v, c, suelo(c))])
    for n, f in (("Combinada segura", segura), ("Combinada dificil", dificil)):
        linea(n, [(c["p"], all(x["ok"] for x in c["patas"])) for v in dias.values() if (c := f(v))])
    linea("Una por partido (--hoy)", [(x["p"], x["ok"]) for v in dias.values() for x in por_partido(v)])
    linea("Dos cosas del mismo partido, cuota 1.30-1.50",
          [(c["p"], all(x["ok"] for x in c["patas"])) for v in dias.values() for c in mismo_partido(v)])
    filas = [f for v in historico(os.path.join(RAIZ, "futbol")).values() for f in v]
    bp = [(acierta(("goles", k), f), c) for f in filas
          for k, c, _ in bien_pagadas(f["mercados"])[:1]]
    if bp:
        print(f"Bien pagadas (cuota 1.40-1.65): {len(bp)}, acierto {sum(o for o, _ in bp) / len(bp):.1%}, "
              f"cuota media {sum(c for _, c in bp) / len(bp):.2f}, "
              f"rentabilidad {sum(o * c for o, c in bp) / len(bp) - 1:+.1%}")
    con = [x for v in dias.values() for x in v if x["cuota"] and x["cuota"] >= 1.5]
    if con:
        print(f"Con cuota Bet365 >= 1.50 y modelo >= 60%: {len(con)}, acierto "
              f"{sum(x['ok'] for x in con) / len(con):.1%}, rentabilidad "
              f"{sum(x['ok'] * x['cuota'] for x in con) / len(con) - 1:+.1%}")


if __name__ == "__main__":
    main()
