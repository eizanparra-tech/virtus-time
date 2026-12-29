"""python -m bot [--dias 2] [--partido arsenal] [--cuota-minima 1.15] [--combinadas] [--solo ...]"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import datos_espn as espn
from . import ficha
from .analisis_futbol import AnalisisLiga, texto
from .conteos import normal
from .datos_futbol import historico, leer
from .elo import EloBaloncesto, EloTenis, sets
from .futbol import ModeloFutbol
from .jugadores import FICHA_FUTBOL, FUTBOL, NBA, ModeloJugadores, limpiar
from .seleccion import bien_pagadas, dificil, mismo_partido, por_partido, segura, simples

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


LIGAS_ESPN = {"E0": "eng.1", "SP1": "esp.1", "D1": "ger.1", "I1": "ita.1", "F1": "fra.1"}
P_LINEAS = (0.6, 0.65, 0.7, 0.75, 0.8, 0.85)
P_MIN = 0.6
CUOTA_MINIMA = 1.15  # equivale a un 87 % de probabilidad; fallo historico inferior al 20 %
POCO_FIABLES = {"jugador faltas"}  # en la zona alta acertaba 8 puntos menos de lo previsto
# Desviacion tipica de los puntos NBA fuera de muestra
SD_NBA = {"total": 18.9, "dif": 14.9, "equipo": 12.0}


FICHAS = {}  # partido -> ficha completa


def nueva_ficha(partido, liga, cuando, secciones, jugadores=(), cuotas=None):
    """cuotas: {opcion: (cuota real, casa)}"""
    FICHAS[partido] = {"partido": partido, "liga": liga, "cuando": cuando.astimezone(MADRID),
                       "secciones": secciones, "jugadores": list(jugadores), "cuotas": cuotas or {}}


ESPERADO = {}  # partido -> resumen de lo que se espera


def suelo(cuota_minima):
    """Probabilidad minima: como mucho 5 puntos por debajo de la que permite esa cuota."""
    return max(P_MIN, 1 / cuota_minima - 0.05)


def pick(deporte, cuando, partido, opcion, p, familia, grupo, fuente, cuota=None, nota=""):
    return {"deporte": deporte.split()[0], "liga": deporte, "cuando": cuando.astimezone(MADRID), "partido": partido,
            "opcion": opcion, "p": p, "familia": familia, "grupo": grupo, "fuente": fuente,
            "cuota": cuota, "nota": nota}


def resumenes(deporte, partidos):
    """Estadisticas de jugador de partidos terminados; se guardan reducidas en disco."""
    base = os.path.join(RAIZ, "jugadores")
    os.makedirs(base, exist_ok=True)
    faltan = [i for i, _ in partidos if not os.path.exists(os.path.join(base, f"{i}.json"))]
    if len(faltan) > 50:
        print(f"  Descargando jugadores de {len(faltan)} partidos (solo la primera vez)...", flush=True)

    def una(i):
        try:
            with urllib.request.urlopen(f"{espn.URL}/{deporte}/summary?event={i}", timeout=40) as r:
                d = espn.jugadores(json.load(r))
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
            print(f"AVISO: sin jugadores del partido {i}: {e}", file=sys.stderr)
            return
        ruta = os.path.join(base, f"{i}.json")
        with open(ruta + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(d, fh)
        os.replace(ruta + ".tmp", ruta)
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(una, faltan))
    for i, _ in sorted(partidos, key=lambda x: x[1]):
        ruta = os.path.join(base, f"{i}.json")
        if os.path.exists(ruta):
            with open(ruta, encoding="utf-8") as fh:
                yield json.load(fh)


def picks_jugadores(m, nombres, deporte, cuando, l, v, grupo, bajas=()):
    out = []
    for yo, rival in ((l, v), (v, l)):
        for i in m.ultimo.get(yo, []):
            if m.ficha[i][0] in bajas:
                continue
            for q in P_LINEAS:
                for s, _, linea, p in m.predecir(i, rival, q):
                    linea = str(linea).replace(".", ",")
                    out.append(pick(deporte, cuando, f"{l} - {v}",
                                    f"{m.ficha[i][0]} mas de {linea} {nombres[s]}", p,
                                    "jugador " + nombres[s], grupo, "espn", nota="si es titular"))
    return out


def futbol(ahora, limite):
    a = ahora.year if ahora.month >= 7 else ahora.year - 1
    temporadas = [f"{y % 100:02}{(y + 1) % 100:02}" for y in (a - 2, a - 1, a)]
    bajar([(f"futbol/{t}.{l}.csv", f"{FD}/mmz4281/{t}/{l}.csv", t != temporadas[-1])
           for t in temporadas for l in LIGAS])
    prox = bajar([("proximos.csv", f"{FD}/fixtures.csv", False)])
    hist, ligas, out, n = historico(os.path.join(RAIZ, "futbol")), {}, [], 0
    propios = {}  # (liga, hora) -> partidos, para unir los jugadores de ESPN
    for f in leer(prox[0]) if prox else []:
        hora = datetime.strptime(f["hora"] or "12:00", "%H:%M").time()
        t = datetime.combine(f["fecha"], hora, LONDRES).astimezone(timezone.utc)
        if not ahora < t < limite:
            continue
        n += 1
        d = f["liga"]
        if d not in ligas:
            ligas[d] = AnalisisLiga(hist.get(d, []), date.today())
        q = {**(f["1x2"] or {}), **(f["goles25"] or {})}
        for k, c, p in bien_pagadas(f["mercados"])[:1]:
            out.append(pick("Futbol " + d, t, f"{f['local']} - {f['visitante']}",
                            texto(("goles", k), f["local"], f["visitante"]), p, "bien pagada",
                            (LIGAS_ESPN.get(d, d), t), "fd", c))
        ESPERADO[f"{f['local']} - {f['visitante']}"] = ligas[d].esperado(f["local"], f["visitante"])
        nueva_ficha(f"{f['local']} - {f['visitante']}", "Futbol " + d, t,
                    ficha.equipos_futbol(ligas[d], f["local"], f["visitante"]), cuotas={
                        texto(("goles", k), f["local"], f["visitante"]): (c, "Bet365")
                        for m in [f["1x2"] or {}, f["goles25"] or {}] + [b for b, _ in f["mercados"]]
                        for k, c in m.items()})
        propios.setdefault((LIGAS_ESPN.get(d), t), []).append((f["local"], f["visitante"]))
        for clave, p in ligas[d].opciones(f["local"], f["visitante"], P_LINEAS):
            out.append(pick("Futbol " + d, t, f"{f['local']} - {f['visitante']}",
                            texto(clave, f["local"], f["visitante"]), p, clave[0],
                            (LIGAS_ESPN.get(d, d), t), "fd",
                            q.get(clave[1]) if clave[0] == "goles" else None))
    # Jugadores: cinco grandes ligas
    meses, y, m = [], a, 8
    while (y, m) <= (limite.year, limite.month):
        meses.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    for d, e in LIGAS_ESPN.items():
        ps = espn.futbol(bajar([(f"espn/{e}.{y}{m:02}.json",
                                 f"{espn.URL}/soccer/{e}/scoreboard?dates={y}{m:02}&limit=200",
                                 date(y, m, 1) + timedelta(40) < ahora.date()) for y, m in meses]))
        prox = [x for x in ps if x[3] and ahora < x[1] < limite]
        if not prox:
            continue
        mod = ModeloJugadores(FICHA_FUTBOL)
        for r in resumenes("soccer/" + e, [(x[0], x[1]) for x in ps if x[2]]):
            mod.actualizar(limpiar(r, FICHA_FUTBOL))
        for _, t, _, _, l, v in prox:
            out += picks_jugadores(mod, FUTBOL, "Futbol " + d, t, l, v, (e, t))
            js = ficha.jugadores_futbol(mod, l, v)
            c = propios.get((e, t), [])
            par = c[0] if len(c) == 1 else ficha.emparejar((l, v), c)
            if par:
                FICHAS[" - ".join(par)]["jugadores"] = js
            else:
                nueva_ficha(f"{l} - {v}", "Futbol " + d, t, [], js)
    return out, n


def nba(ahora, limite):
    url = espn.URL + "/basketball/nba"
    a = ahora.year if ahora.month >= 9 else ahora.year - 1
    meses = [(y, m) for t in (a - 1, a) for y, m in
             [(t, x) for x in (10, 11, 12)] + [(t + 1, x) for x in range(1, 7)]
             if (y, m) <= (limite.year, limite.month)]
    G = [g for g in espn.nba(bajar(
        [(f"nba/{y}{m:02}.json", f"{url}/scoreboard?dates={y}{m:02}&limit=500",
          date(y, m, 1) + timedelta(40) < ahora.date()) for y, m in meses])) if g["tipo"] in (2, 3)]
    r = bajar([("bajas_nba.json", url + "/injuries", False)])
    if not r:
        print("AVISO: sin lista de lesionados, la NBA se omite", file=sys.stderr)
        return [], 0
    bajas = espn.bajas_nba(r[0])
    jugados = [g for g in G if g["puntos"]]
    prox = [g for g in G if g["previo"] and ahora < g["fecha"] < limite]
    if not prox or not jugados:
        return [], 0
    elo, temporada = EloBaloncesto(escala=ESCALA_NBA), None
    for g in jugados:
        if temporada != g["temporada"]:
            elo.nueva_temporada()
            temporada = g["temporada"]
        elo.actualizar(g["local"], g["visitante"], *g["puntos"], neutral=g["neutral"])
    pts = ModeloFutbol(semivida=60, regresion=5).ajustar(
        [(g["fecha"].date(), g["local"], g["visitante"], *g["puntos"]) for g in jugados],
        ahora.date() + timedelta(1))
    jug = ModeloJugadores(NBA)
    for r in resumenes("basketball/nba", [(g["id"], g["fecha"]) for g in jugados
                                          if g["temporada"] == temporada]):
        jug.actualizar(limpiar(r, NBA))
    out = []
    for g in prox:
        l, v = g["local"], g["visitante"]
        fuera = bajas.get(l, set()) | bajas.get(v, set())
        resta, faltan = {"home": 0.0, "away": 0.0}, []
        for j, (s, x) in g["anotadores"].items():
            if j in bajas.get(l if s == "home" else v, ()):
                resta[s] += 0.2 * x  # regla sencilla, no validada
                faltan.append(j)
        nota = "baja: " + ", ".join(faltan) if faltan else ""
        add = lambda op, p, fam, q=None: out.append(pick(
            "NBA", g["fecha"], f"{l} - {v}", op, p, fam, ("nba", g["id"]), "espn", q, nota))
        p = elo.predecir(l, v, resta["home"], resta["away"], g["neutral"])
        for k, e in (("1", l), ("2", v)):
            add("gana " + e, p[k], "ganador NBA", (g["cuotas"] or {}).get(k))
        x, y = pts.goles_esperados(l, v)
        x, y = x - resta["home"], y - resta["away"]
        ESPERADO[f"{l} - {v}"] = f"puntos {x:.0f}-{y:.0f}"
        nueva_ficha(f"{l} - {v}", "NBA", g["fecha"], ficha.equipos_nba(l, v, p, x, y, SD_NBA),
                    ficha.jugadores_nba(jug, l, v, fuera), {
                        "gana " + e: (g["cuotas"][k], "DraftKings") for k, e in (("1", l), ("2", v))
                        if g["cuotas"]})
        for q in P_LINEAS:
            for quien, mu, sd, fam in (("", x + y, SD_NBA["total"], "puntos totales"),
                                       (" de " + l, x, SD_NBA["equipo"], "puntos equipo"),
                                       (" de " + v, y, SD_NBA["equipo"], "puntos equipo")):
                for signo, linea, pr in normal(mu, sd, q):
                    add(f"{'mas' if signo == '+' else 'menos'} de {linea:.1f} puntos{quien}".replace(".", ","), pr, fam)
            for e, mu in ((l, x - y), (v, y - x)):
                _, linea, pr = normal(mu, SD_NBA["dif"], q)[0]
                add(f"{e} con handicap {-linea:+.1f}".replace(".", ","), pr, "handicap NBA")
        out += picks_jugadores(jug, NBA, "NBA", g["fecha"], l, v, ("nba", g["id"]), fuera)
    return out, len(prox)


def tenis(ahora, limite):
    hoy = ahora.date()
    lunes = hoy - timedelta(hoy.weekday())
    dias = [lunes - timedelta(7 * i) for i in range(1, 104)]
    tareas = [(f"tenis/{t}.{d:%Y%m%d}.json", f"{espn.URL}/tennis/{t}/scoreboard?dates={d:%Y%m%d}",
               d < hoy - timedelta(21)) for t in ("atp", "wta")
              for d in dias + [hoy + timedelta(i) for i in range((limite.date() - hoy).days + 1)]]
    m, out, n = EloTenis(escala=ESCALA_TENIS), [], 0
    for x in espn.tenis(bajar(tareas)):
        a, b = x["a"], x["b"]
        if x["ganador"]:
            m.actualizar(x["ganador"], b if x["ganador"] == a else a, x["superficie"])
        elif x["previo"] and ahora < x["fecha"] < limite:
            n += 1
            if min(m.n[a], m.n[b]) < 15:
                continue  # sin historial suficiente no se opina
            p = m.predecir(a, b, x["superficie"], x["sets"])["1"]
            ESPERADO[f"{a} - {b}"] = f"victoria {p:.0%}-{1 - p:.0%}"
            ops = [("gana " + a, p, "ganador tenis"), ("gana " + b, 1 - p, "ganador tenis")]
            if x["sets"] == 3:
                s = sets(p)
                ops += [(f"{a} gana al menos un set", s["a"], "sets"),
                        (f"{b} gana al menos un set", s["b"], "sets"),
                        ("se decide en 2 sets", s["dos"], "sets")]
            nueva_ficha(f"{a} - {b}", "Tenis", x["fecha"], [("Mercados", [(o, q) for o, q, _ in ops])])
            for op, q, fam in ops:
                out.append(pick("Tenis", x["fecha"], f"{a} - {b}", op, q, fam,
                                ("tenis", a, b), "espn", nota=x["torneo"]))
    return out, n


def _linea(x):
    c = f"{x['cuando']:%H:%M}  {x['liga']}  {x['partido']}  ->  {x['opcion']}"
    if x["cuota"]:
        c += f"  [cuota vista {x['cuota']:.2f}]"
    return c + (f"  ({x['nota']})" if x["nota"] else "")


def main():
    ap = argparse.ArgumentParser(prog="python -m bot")
    ap.add_argument("--cuota-minima", type=float, default=CUOTA_MINIMA,
                    help="mas alta = mas fallos (1.5 falla 1 de cada 3)")
    ap.add_argument("--max-dia", type=int, default=3, help="como maximo; no se rellena")
    ap.add_argument("--combinadas", action="store_true")
    ap.add_argument("--dias", type=int, default=2)
    ap.add_argument("--partido", help="muestra TODOS los mercados de los partidos con ese texto")
    ap.add_argument("--hoy", action="store_true",
                    help="una recomendacion para cada partido de las proximas 24 horas")
    ap.add_argument("--web", metavar="FICHERO", help="guarda la ficha completa de cada partido en HTML")
    ap.add_argument("--solo", default="futbol,nba,tenis")
    a = ap.parse_args()
    if not 1.1 <= a.cuota_minima < 1 / P_MIN:
        ap.error("--cuota-minima debe estar entre 1.10 y 1.66")
    deportes = {"futbol": futbol, "nba": nba, "tenis": tenis}
    if set(a.solo.split(",")) - set(deportes):
        ap.error("--solo admite futbol, nba y tenis")
    ahora, picks = datetime.now(timezone.utc), []
    for d in a.solo.split(","):
        ps, n = deportes[d](ahora, ahora + timedelta(1 if a.hoy else a.dias))
        # El mismo mercado puede salir por varios minimos: se queda uno.
        unicos = {(x["partido"], x["opcion"], x["familia"] == "bien pagada"): x for x in ps if x["p"] >= P_MIN}
        print(f"{d}: {n} partidos, {len(unicos)} apuestas posibles analizadas")
        picks += unicos.values()
    if a.web:
        for f in FICHAS.values():
            f["top"] = ficha.lo_mas_claro(f["secciones"], f["jugadores"])
        with open(a.web, "w", encoding="utf-8") as fh:
            fh.write(ficha.html(list(FICHAS.values()), ahora.astimezone(MADRID)))
        print(f"Ficha de {len(FICHAS)} partidos guardada en {a.web}")
        return
    if a.hoy:
        # Las de jugador se omiten: dependen de una alineacion que aun no se conoce.
        ps = por_partido([x for x in picks if x["familia"] != "bien pagada"
                          and not x["familia"].startswith("jugador")])
        print("\nUna recomendacion por partido, por hora. (*) = las 3 mas probables")
        for x in sorted(ps, key=lambda x: x["cuando"]):
            estrella = "*" if any(x is y for y in ps[:3]) else " "
            print(f"\n{estrella} {x['cuando']:%d/%m %H:%M}  {x['liga']}  {x['partido']}\n"
                  f"    {x['opcion']}  |  {x['p']:.0%}  |  solo si pagan {1 / x['p']:.2f} o mas\n"
                  f"    Se espera: {ESPERADO.get(x['partido'], '')}")
        if not ps:
            print("  No hay partidos con datos suficientes.")
        print("\nHoras de Madrid. Son probabilidades: a este nivel falla 1 de cada 5.")
        return
    if a.partido:
        texto_ = a.partido.casefold()
        for x in sorted((x for x in picks if texto_ in x["partido"].casefold()),
                        key=lambda x: (x["partido"], x["familia"], -x["p"])):
            print(f"{x['p']:.0%}  minimo {1 / x['p']:.2f}  {_linea(x)}")
        return
    for dia in sorted({x["cuando"].date() for x in picks}):
        hoy = [x for x in picks if x["cuando"].date() == dia]
        buenas = [x for x in hoy if x["familia"] == "bien pagada"]
        hoy = [x for x in hoy if x["familia"] != "bien pagada"]
        print(f"\n=== {dia:%d/%m/%Y} ===")
        print("CUOTA 1.40-1.65 EN BET365 (historico: acierta unas 7 de cada 10)")
        for x in sorted(buenas, key=lambda x: -x["p"])[:a.max_dia]:
            print(f"  {_linea(x)}  consenso {x['p']:.0%}")
        if not buenas:
            print("  Ninguna cumple: no apostar a esta cuota.")
        print("DOS COSAS DEL MISMO PARTIDO, CUOTA 1.30-1.50")
        parejas = mismo_partido(hoy, maximo=a.max_dia)
        for c in parejas:
            x, y = c["patas"]
            print(f"  {c['p']:.0%}  juega si pagan {1 / c['p']:.2f} o mas  {_linea(x)}  +  {y['opcion']}"
                  + (f"  ({y['nota']})" if y["nota"] else ""))
        if not parejas:
            print("  Ninguna.")
        print("SEGURAS, CUOTA BAJA")
        elegidos = simples([x for x in hoy if x["familia"] not in POCO_FIABLES],
                           a.cuota_minima, suelo(a.cuota_minima), a.max_dia)
        for x in elegidos:
            print(f"  {x['p']:.0%}  juega si pagan {1 / x['p']:.2f} o mas  {_linea(x)}")
        if not elegidos:
            print("  Nada lo bastante seguro: no apostar.")
        if not a.combinadas:
            continue
        for titulo, c in (("COMBINADA SEGURA", segura(hoy)), ("COMBINADA DIFICIL", dificil(hoy))):
            if c:
                print(f"{titulo}: {c['p']:.0%}  juega si pagan {1 / c['p']:.2f} o mas")
                for x in c["patas"]:
                    print(f"  {x['p']:.0%}  {_linea(x)}")
    print("\nHoras de Madrid. Probabilidades por estadisticas, no garantias. Si pagan menos del "
          "minimo, no compensa.\nComprueba alineaciones antes de jugar mercados de jugador.")


if __name__ == "__main__":
    main()
