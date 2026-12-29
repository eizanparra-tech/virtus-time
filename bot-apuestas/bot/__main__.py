"""python -m bot [--cuota-minima 1.5] [--minimo 0.6] [--max-dia 3] [--dias 3] [--solo futbol,nba,tenis]"""
import argparse
import os
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import datos_espn as espn
from .combinadas import combinar, mejores_del_dia
from .datos_futbol import como_partidos, historico, leer
from .elo import EloBaloncesto, EloTenis
from .futbol import ModeloFutbol
from .seleccion import sin_margen

RAIZ = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "datos")
FD = "https://www.football-data.co.uk"
LIGAS = ("E0 E1 E2 E3 EC SC0 SC1 SC2 SC3 D1 D2 I1 I2 SP1 SP2 F1 F2 N1 B1 P1 T1 G1").split()
MADRID, LONDRES = ZoneInfo("Europe/Madrid"), ZoneInfo("Europe/London")
# Calibracion obtenida con historico (ver README)
ESCALA_NBA, ESCALA_TENIS = 0.88, 0.74


def bajar(tareas):
    """[(fichero, url, fijo)]. Los ficheros `fijo` ya guardados no se vuelven a pedir."""
    def una(t):
        ruta, url, fijo = os.path.join(RAIZ, t[0]), t[1], t[2]
        if fijo and os.path.exists(ruta):
            return ruta
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        try:
            with urllib.request.urlopen(url, timeout=40) as r:
                cuerpo = r.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            print(f"AVISO: no se pudo bajar {url}: {e}", file=sys.stderr)
            return None  # nunca se usan en silencio datos viejos
        with open(ruta + ".tmp", "wb") as fh:
            fh.write(cuerpo)
        os.replace(ruta + ".tmp", ruta)
        return ruta
    with ThreadPoolExecutor(6) as ex:
        return [r for r in ex.map(una, tareas) if r]


def pick(deporte, cuando, partido, opcion, p, cuota, nota):
    return {"deporte": deporte, "cuando": cuando.astimezone(MADRID), "partido": partido,
            "opcion": opcion, "p": p, "cuota": cuota, "nota": nota}


def futbol(ahora, limite, minimo):
    a = ahora.year if ahora.month >= 7 else ahora.year - 1
    temporadas = [f"{y % 100:02}{(y + 1) % 100:02}" for y in (a - 2, a - 1, a)]
    bajar([(f"futbol/{t}.{l}.csv", f"{FD}/mmz4281/{t}/{l}.csv", t != temporadas[-1])
           for t in temporadas for l in LIGAS])
    prox = bajar([("proximos.csv", f"{FD}/fixtures.csv", False)])
    if not prox:
        return [], 0
    hist, modelos, out, n = historico(os.path.join(RAIZ, "futbol")), {}, [], 0
    for f in leer(prox[0]):
        hora = datetime.strptime(f["hora"] or "12:00", "%H:%M").time()
        t = datetime.combine(f["fecha"], hora, LONDRES)
        if not ahora < t < limite or not f["1x2"]:
            continue
        n += 1
        l = f["liga"]
        if l not in modelos:
            modelos[l] = (ModeloFutbol().ajustar(como_partidos(hist[l]), date.today())
                          if hist.get(l) else None)
        m, pm = modelos[l], sin_margen(f["1x2"])
        propio = (m.predecir(f["local"], f["visitante"])
                  if m and f["local"] in m.idx and f["visitante"] in m.idx else {})
        nombres = {"1": "gana " + f["local"], "2": "gana " + f["visitante"],
                   "+2.5": "mas de 2,5 goles", "-2.5": "menos de 2,5 goles"}
        for q in (f["1x2"], f["goles25"]):
            for k, p in (sin_margen(q) if q else {}).items():
                if k in nombres and p >= minimo:
                    nota = "Bet365" + (f"; modelo propio {propio[k]:.0%}" if propio else "")
                    out.append(pick("Futbol " + l, t, f"{f['local']} - {f['visitante']}",
                                    nombres[k], p, q[k], nota))
    return out, n


def nba(ahora, limite, minimo):
    url = espn.URL + "/basketball/nba"
    a = ahora.year if ahora.month >= 9 else ahora.year - 1
    meses = [(y, m) for t in (a - 1, a) for y, m in
             [(t, x) for x in (10, 11, 12)] + [(t + 1, x) for x in range(1, 7)]
             if (y, m) <= (limite.year, limite.month)]
    rutas = bajar([(f"nba/{y}{m:02}.json", f"{url}/scoreboard?dates={y}{m:02}&limit=500",
                    date(y, m, 1) + timedelta(40) < ahora.date()) for y, m in meses])
    r = bajar([("bajas_nba.json", url + "/injuries", False)])
    bajas = espn.bajas_nba(r[0]) if r else {}
    m, temporada, out, n = EloBaloncesto(escala=ESCALA_NBA), None, [], 0
    for g in espn.nba(rutas):
        if g["tipo"] not in (2, 3):
            continue
        l, v = g["local"], g["visitante"]
        if g["puntos"]:
            if temporada != g["temporada"]:
                m.nueva_temporada()
                temporada = g["temporada"]
            m.actualizar(l, v, *g["puntos"], neutral=g["neutral"])
            continue
        if not (g["previo"] and ahora < g["fecha"] < limite):
            continue
        n += 1
        # Si falta el maximo anotador se resta un 20 % de sus puntos (regla, no validada).
        fuera = {"home": 0.0, "away": 0.0}
        faltan = []
        for j, (s, pts) in g["anotadores"].items():
            if j in bajas.get(l if s == "home" else v, ()):
                fuera[s] += 0.2 * pts
                faltan.append(j)
        p = m.predecir(l, v, fuera["home"], fuera["away"], g["neutral"])
        nota = f"modelo {{:.0%}}{'; baja: ' + ', '.join(faltan) if faltan else ''}"
        q = g["cuotas"]
        pm = sin_margen(q) if q else None
        final = {k: (p[k] + pm[k]) / 2 if pm else p[k] for k in p}
        k = max(final, key=final.get)
        if final[k] >= minimo:
            out.append(pick("NBA", g["fecha"], f"{l} - {v}", "gana " + (l if k == "1" else v), final[k],
                            q and q[k], nota.format(p[k]) + ("; cuota DraftKings" if q else "")))
    return out, n


def tenis(ahora, limite, minimo):
    hoy = ahora.date()
    lunes = hoy - timedelta(hoy.weekday())
    dias = [lunes - timedelta(7 * i) for i in range(1, 104)]
    tareas = [(f"tenis/{t}.{d:%Y%m%d}.json", f"{espn.URL}/tennis/{t}/scoreboard?dates={d:%Y%m%d}",
               d < hoy - timedelta(21)) for t in ("atp", "wta")
              for d in dias + [hoy, limite.date()]]
    m, out, n = EloTenis(escala=ESCALA_TENIS), [], 0
    for x in espn.tenis(bajar(tareas)):
        if x["ganador"]:
            perdedor = x["b"] if x["ganador"] == x["a"] else x["a"]
            m.actualizar(x["ganador"], perdedor, x["superficie"])
        elif x["previo"] and ahora < x["fecha"] < limite:
            n += 1
            if min(m.n[x["a"]], m.n[x["b"]]) < 15:
                continue  # sin historial suficiente no se opina
            p = m.predecir(x["a"], x["b"], x["superficie"], x["sets"])
            k = max(p, key=p.get)
            if p[k] >= minimo:
                out.append(pick("Tenis", x["fecha"], f"{x['a']} - {x['b']}",
                                "gana " + (x["a"] if k == "1" else x["b"]), p[k], None, x["torneo"]))
    return out, n


def main():
    ap = argparse.ArgumentParser(prog="python -m bot")
    ap.add_argument("--minimo", type=float, default=0.6, help="probabilidad minima de cada pick")
    ap.add_argument("--cuota-minima", type=float, default=1.5)
    ap.add_argument("--cuota-reserva", type=float, default=1.25,
                    help="cuota minima los dias sin nada mejor (exige 70%% de probabilidad)")
    ap.add_argument("--max-dia", type=int, default=3)
    ap.add_argument("--dias", type=int, default=3)
    ap.add_argument("--solo", default="futbol,nba,tenis")
    a = ap.parse_args()
    if not 0.5 <= a.minimo < 1:
        ap.error("--minimo debe estar entre 0.5 y 1")
    ahora = datetime.now(timezone.utc)
    picks = []
    for d in a.solo.split(","):
        ps, n = {"futbol": futbol, "nba": nba, "tenis": tenis}[d](
            ahora, ahora + timedelta(a.dias), a.minimo)
        print(f"{d}: {n} partidos analizados")
        picks += ps
    dias = sorted({x["cuando"].date() for x in picks} | {ahora.astimezone(MADRID).date()})
    for dia in dias:
        hoy = [x for x in picks if x["cuando"].date() == dia]
        con = [x for x in hoy if x["cuota"]]
        print(f"\n=== {dia:%d/%m/%Y} ===")
        elegidos = mejores_del_dia([x for x in con if x["cuota"] >= a.cuota_minima], a.max_dia)
        if not elegidos:
            elegidos = mejores_del_dia([x for x in con if x["cuota"] >= a.cuota_reserva
                                        and x["p"] >= max(a.minimo, 0.7)], a.max_dia)
            if elegidos:
                print(f"  Nada a {a.cuota_minima:.2f}; bajo a {a.cuota_reserva:.2f}:")
        for x in elegidos:
            print(f"  {x['p']:.0%}  cuota {x['cuota']:.2f}  valor {x['p'] * x['cuota'] - 1:+.1%}  "
                  f"{x['cuando']:%H:%M}  {x['deporte']}  {x['partido']} -> {x['opcion']}  ({x['nota']})")
        if not elegidos:
            print(f"  Nada que cumpla los minimos: no apostar.")
        combos = combinar(con, p_min=0.5, cuota_min=a.cuota_minima, maximo=1)
        for c in combos:
            print(f"  Combinada {c['p']:.0%}  cuota {c['cuota']:.2f}  valor {c['valor']:+.1%}  "
                  + " + ".join(f"{x['opcion']} [{x['partido']}]" for x in c["patas"]))
        sin = mejores_del_dia([x for x in hoy if not x["cuota"]], a.max_dia)
        for x in sin:
            print(f"  Sin cuota aun: {x['p']:.0%}  {x['deporte']}  {x['partido']} -> {x['opcion']}  "
                  f"({x['nota']}); solo si pagan {max(a.cuota_minima, 1 / x['p']):.2f} o mas")
    print("\nValor negativo: a la larga esa cuota pierde dinero aunque acierte mucho.")
    print("Horas de Madrid. Son probabilidades, no garantias. Comprueba cuota y alineaciones antes.")


if __name__ == "__main__":
    main()
