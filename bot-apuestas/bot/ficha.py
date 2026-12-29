"""Ficha completa de cada partido (todas las opciones, seguras o no) y pagina HTML para verla."""
from difflib import SequenceMatcher
from html import escape
from statistics import NormalDist
from unicodedata import normalize

from .analisis_futbol import DISPERSION, EXCLUIDOS, STATS, texto
from .conteos import distribucion

GRUPOS_GOLES = [
    ("Quién gana", ["1", "X", "2", "1X", "X2", "12"]),
    ("Goles", ["+0.5", "+1.5", "+2.5", "+3.5", "+4.5", "-2.5", "-3.5", "-4.5", "-5.5", "goles 1-3", "goles 2-4",
               "ambos_marcan", "no_ambos_marcan"]),
    ("Goles de cada equipo", [f"{q} marca {x}" for q in "LV" for x in ("+0.5", "+1.5", "+2.5", "-1.5", "-2.5")]),
    ("Hándicap y margen", [f"{q} {x}" for q in "LV" for x in
                           ("gana por 1 o 2", "handicap -1.5", "handicap -2.5", "handicap +1.5", "handicap +2.5")]),
    ("Dos cosas juntas", ["1X y +1.5", "1X y -4.5", "X2 y +1.5", "X2 y -4.5"]),
]


def equipos_futbol(analisis, l, v):
    """[(titulo, [(opcion, p)])] con todos los mercados de equipo."""
    out = []
    if analisis._vale(analisis.goles, l, v):
        p = analisis.goles.predecir(l, v)
        out += [(t, [(texto(("goles", k), l, v), p[k]) for k in ks if k not in EXCLUIDOS])
                for t, ks in GRUPOS_GOLES]
    for s, titulo in (("C", "Córners"), ("ST", "Tiros a puerta"), ("S", "Tiros"), ("Y", "Tarjetas amarillas")):
        m = analisis.stats[s]
        if not analisis._vale(m, l, v):
            continue
        a, b = m.goles_esperados(l, v)
        filas = []
        for lado, mu, d in zip("TLV", (a + b, a, b), DISPERSION[s]):
            acumulada = 0.0
            for k, x in enumerate(distribucion(mu, d)):
                acumulada += x
                for signo, p in (("+", 1 - acumulada), ("-", acumulada)):
                    if 0.3 <= p <= 0.92 and not (s == "S" and signo == "-") and (s != "S" or k % 2):
                        filas.append((texto((s, lado, signo, k + 0.5), l, v), p))
        out.append((titulo, filas))
    return out


def jugadores_futbol(m, l, v):
    """[(equipo, columnas, [(nombre, [p...])])] con el ultimo once conocido."""
    cols = [("Tiros 1+", "totalShots", 1), ("2+", "totalShots", 2), ("3+", "totalShots", 3),
            ("A puerta 1+", "shotsOnTarget", 1), ("2+", "shotsOnTarget", 2),
            ("Gol", None, 1), ("Asist.", "goalAssists", 1),
            ("Falta 1+", "foulsCommitted", 1), ("2+", "foulsCommitted", 2), ("Amarilla", "yellowCards", 1)]
    return _jugadores(m, l, v, cols)


def jugadores_nba(m, l, v, fuera):
    cols = [(f"{n}+ pts", "PTS", n) for n in (10, 15, 20, 25)] + [(f"{n}+ reb", "REB", n) for n in (4, 6, 8, 10)] \
        + [(f"{n}+ asis", "AST", n) for n in (2, 4, 6, 8)]
    return _jugadores(m, l, v, cols, fuera)


def _jugadores(m, l, v, cols, fuera=()):
    out = []
    for yo, rival in ((l, v), (v, l)):
        filas = []
        for i in m.ultimo.get(yo, []):
            # Los porteros (ni un tiro en su historial) no aportan nada a la tabla.
            if "totalShots" in m.stats and not any(x["totalShots"] for x in m.hist[i]):
                continue
            if m.ficha[i][0] in fuera or m.esperado(i, cols[0][1], rival) is None:
                continue
            filas.append((m.ficha[i][0], [m.prob_gol(i, rival) if s is None else m.al_menos(i, s, rival, n)
                                          for _, s, n in cols]))
        if filas:
            out.append((yo, [c[0] for c in cols], sorted(filas, key=lambda z: -z[1][0])))
    return out


def equipos_nba(l, v, p, x, y, sd):
    def escalera(mu, sigma, sufijo):
        d, filas = NormalDist(mu, sigma), []
        for z in (-1.2, -0.8, -0.4, 0, 0.4, 0.8, 1.2):
            linea = round(mu + z * sigma) + 0.5
            mas = 1 - d.cdf(linea)
            filas.append((f"mas de {linea:.1f}{sufijo}".replace(".", ","), mas))
            filas.append((f"menos de {linea:.1f}{sufijo}".replace(".", ","), 1 - mas))
        return [f for f in filas if f[1] >= 0.4]
    margen = NormalDist(x - y, sd["dif"])
    hand = [(f"{l} con handicap {-h:+.1f}".replace(".", ","), 1 - margen.cdf(h))
            for h in (-15.5, -10.5, -5.5, 5.5, 10.5)]
    hand += [(f"{v} con handicap {h:+.1f}".replace(".", ","), margen.cdf(h)) for h in (-10.5, -5.5, 5.5, 10.5, 15.5)]
    return [("Quién gana", [("gana " + l, p["1"]), ("gana " + v, p["2"])]), ("Hándicap", hand),
            ("Puntos totales", escalera(x + y, sd["total"], " puntos")),
            ("Puntos de cada equipo", escalera(x, sd["equipo"], f" puntos de {l}")
             + escalera(y, sd["equipo"], f" puntos de {v}"))]


def lo_mas_claro(secciones, jugadores):
    """La mejor opcion de cada apartado (70-84 %) y los dos jugadores con mas opciones."""
    out = []
    for _, filas in secciones:
        buenas = [f for f in filas if 0.70 <= f[1] <= 0.84]
        if buenas:
            out.append(max(buenas, key=lambda f: f[1]))
    js = []
    for eq, cols, filas in jugadores:
        base = ""
        for nombre, ps in filas:
            suyas = []
            for c, p in zip(cols, ps):
                if c[0].isdigit() and " " not in c:  # "2+" hereda el nombre de la columna anterior
                    c = f"{base} {c}"
                elif c[-1] == "+" and " " in c:
                    base = c.rsplit(" ", 1)[0]
                if p is not None and 0.70 <= p <= 0.84 and "Falta" not in c:
                    suyas.append((f"{nombre} ({eq}): {c}", p))
            if suyas:
                js.append(max(suyas, key=lambda f: f[1]))
    return out + sorted(js, key=lambda f: -f[1])[:2]


def _tildes(s):
    for a, b in (("mas de", "más de"), ("corners", "córners"), ("handicap", "hándicap")):
        s = s.replace(a, b)
    return s[0].upper() + s[1:]


def _normal(s):
    s = normalize("NFKD", s).encode("ascii", "ignore").decode().lower().replace("nott'm", "nottingham")
    return " ".join(w for w in s.replace("man ", "manchester ").replace("ath ", "athletic ").split()
                    if w not in ("fc", "cf", "real", "club"))


def emparejar(partido, candidatos, minimo=0.55):
    """Busca (local, visitante) entre nombres escritos de otra manera. None si no esta claro."""
    parecido = lambda a, b: SequenceMatcher(None, _normal(a), _normal(b)).ratio()
    notas = sorted(((min(parecido(partido[0], c[0]), parecido(partido[1], c[1])), c) for c in candidatos),
                   reverse=True)
    if not notas or notas[0][0] < minimo or (len(notas) > 1 and notas[0][0] - notas[1][0] < 0.1):
        return None
    return notas[0][1]


CSS = """:root{--f:#f6f7f4;--c:#fff;--t:#16211b;--s:#5d6b63;--l:#dde3dc;--a:#0b6b43;--m:#6b5600;--b:#e3f3e9;--n:#ffef9e}
@media(prefers-color-scheme:dark){:root{--f:#101613;--c:#18201c;--t:#e9efea;--s:#9aa89f;--l:#2b3630;--a:#6fd6a3;--m:#ffe36b;--b:#173526;--n:#443b0c}}
*{box-sizing:border-box}body{margin:0;background:var(--f);color:var(--t);font:16px/1.45 system-ui,sans-serif}
main{max-width:860px;margin:auto;padding:20px 14px 60px}h1{font-size:1.5rem;margin:0 0 4px}p{color:var(--s);margin:4px 0 14px}
input{width:100%;font:inherit;padding:11px 12px;border:1px solid var(--l);border-radius:8px;background:var(--c);color:var(--t);margin-bottom:12px}
details{border:1px solid var(--l);border-radius:8px;background:var(--c);margin:8px 0}summary{cursor:pointer;padding:12px;font-weight:600}
summary small{display:block;font-weight:400;color:var(--s)}details details{margin:8px 12px}details details summary{padding:10px 12px}
ul{list-style:none;margin:0;padding:0 12px 10px}li{display:flex;gap:10px;justify-content:space-between;padding:7px 0;border-top:1px solid var(--l)}
b{font-variant-numeric:tabular-nums;white-space:nowrap;padding:1px 7px;border-radius:5px;font-weight:600}
.a{background:var(--b);color:var(--a)}.m{background:var(--n);color:var(--m)}.r{color:var(--s)}li i{font-style:normal;color:var(--s);font-weight:400;font-size:.85em}
.x{overflow-x:auto;padding:0 12px 12px}table{border-collapse:collapse;font-size:.88rem;white-space:nowrap}th,td{padding:6px 7px;text-align:right;border-top:1px solid var(--l)}
th:first-child,td:first-child{text-align:left;position:sticky;left:0;background:var(--c)}th{color:var(--s);font-weight:500}h3{font-size:.95rem;margin:12px 12px 4px}"""


def _clase(p):
    p = round(p, 2)  # el color coincide con el porcentaje que se lee
    return "a" if p >= 0.80 else "m" if p >= 0.75 else "r"


def html(fichas, generado):
    """fichas: [{partido, liga, cuando, secciones, jugadores, top}]"""
    li = lambda o, p: (f"<li><span>{escape(_tildes(o))}</span><b class={_clase(p)}>{p:.0%} "
                       f"<i>{1 / max(p, 0.001):.2f}</i></b></li>")
    cuerpo = []
    for f in sorted(fichas, key=lambda f: f["cuando"]):
        h = [f"<details class=p><summary>{escape(f['partido'])}<small>{f['cuando']:%d/%m %H:%M} · "
             f"{escape(f['liga'])}</small></summary>"]
        if f["top"]:
            h.append("<details open><summary>Lo más claro</summary><ul>"
                     + "".join(li(o, p) for o, p in f["top"]) + "</ul></details>")
        for t, filas in f["secciones"]:
            if filas:
                h.append(f"<details><summary>{escape(t)}</summary><ul>"
                         + "".join(li(o, p) for o, p in filas) + "</ul></details>")
        if f["jugadores"]:
            h.append("<details><summary>Jugadores</summary>")
            for eq, cols, filas in f["jugadores"]:
                h.append(f"<h3>{escape(eq)}</h3><div class=x><table><tr><th>Si es titular</th>"
                         + "".join(f"<th>{escape(c)}</th>" for c in cols) + "</tr>")
                for nombre, ps in filas:
                    h.append(f"<tr><td>{escape(nombre)}</td>" + "".join(
                        "<td>–</td>" if p is None else f"<td><b class={_clase(p)}>{p:.0%}</b></td>" for p in ps) + "</tr>")
                h.append("</table></div>")
            h.append("</details>")
        cuerpo.append("".join(h) + "</details>")
    return f"""<!DOCTYPE html><html lang=es><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Fichas de partidos</title><style>{CSS}</style><main><h1>Fichas de partidos</h1>
<p>Actualizado el {generado:%d/%m/%Y a las %H:%M} (Madrid). Junto a cada probabilidad va la cuota mínima para que compense. Si pagan menos, déjala. Verde: 80 % o más. Amarillo: de 75 a 79 %. Gris: menos de 75 %.</p>
<input type=search placeholder="Busca un equipo o jugador" aria-label="Busca un equipo o jugador">{''.join(cuerpo)}</main>
<script>document.querySelector('input').oninput=e=>{{const q=e.target.value.toLowerCase();
document.querySelectorAll('.p').forEach(d=>d.hidden=!d.textContent.toLowerCase().includes(q))}}</script></html>"""
