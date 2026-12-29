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


def opciones_jugadores(jugadores, minimo):
    """[(jugador, opcion, p)] de las tablas de jugadores que llegan al minimo."""
    out = []
    for eq, cols, filas in jugadores:
        for nombre, ps in filas:
            base = ""
            for c, p in zip(cols, ps):
                if c[0].isdigit() and " " not in c:  # "2+" hereda el nombre de la columna anterior
                    c = f"{base} {c}"
                elif c[-1] == "+" and " " in c:
                    base = c.rsplit(" ", 1)[0]
                if p is not None and p >= minimo:
                    out.append((nombre, f"{nombre} ({eq}): {c}", p))
    return out


def lo_mas_claro(secciones, jugadores):
    """La mejor opcion de cada apartado (70-90 %) y los dos jugadores con mas opciones."""
    out = []
    for _, filas in secciones:
        buenas = [f for f in filas if 0.70 <= f[1] <= 0.90]
        if buenas:
            out.append(max(buenas, key=lambda f: f[1]))
    js = {}
    for nombre, o, p in opciones_jugadores(jugadores, 0.70):
        if p <= 0.90 and "Falta" not in o and p > js.get(nombre, ("", 0))[1]:
            js[nombre] = (o, p)
    return out + sorted(js.values(), key=lambda f: -f[1])[:2]


def candidatas(f, maximo=3):
    """Opciones del 80 % o mas, sin cuota conocida, con mas opciones de pagar 1,20.

    Son las mas cercanas al 80 %: cuanto mas segura es una apuesta, menos paga.
    """
    bloques = f["secciones"] + [("Jugadores", [(o, p) for _, o, p in opciones_jugadores(f["jugadores"], 0.80)
                                               if "Falta" not in o])]
    mejores = []
    for _, filas in bloques:
        buenas = [x for x in filas if x[1] >= 0.80 and x[0] not in f["cuotas"]]
        if buenas:
            mejores.append(min(buenas, key=lambda x: x[1]))
    return sorted(mejores, key=lambda x: x[1])[:maximo]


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


CSS = """:root{--f:#f6f7f4;--c:#fff;--t:#16211b;--s:#5d6b63;--l:#dde3dc;--a:#0b6b43;--m:#6b5600;--b:#d3efdf;--n:#ffef9e;--g:#e9ece8}
@media(prefers-color-scheme:dark){:root{--f:#101613;--c:#18201c;--t:#e9efea;--s:#9aa89f;--l:#2b3630;--a:#6fd6a3;--m:#ffe36b;--b:#173f2b;--n:#443b0c;--g:#28312c}}
*{box-sizing:border-box}body{margin:0;background:var(--f);color:var(--t);font:16px/1.45 system-ui,sans-serif}
main{max-width:860px;margin:auto;padding:20px 14px 60px}h1{font-size:1.5rem;margin:0 0 4px}p{color:var(--s);margin:4px 0 14px}
h2{font-size:1.15rem;margin:18px 0 4px}h3 small{font-weight:400;color:var(--s)}
#bp{width:100%;font:600 1rem system-ui,sans-serif;padding:12px;border:0;border-radius:8px;background:#0b6b43;color:#fff;cursor:pointer;margin-bottom:12px;position:sticky;top:8px;z-index:2}
#per .x{padding:0}#per h3{margin:14px 0 4px}#per ul{padding:0}#per table{width:100%;white-space:normal}#per tbody tr{cursor:pointer}
#per td:nth-child(2),#per th:nth-child(2){text-align:left}#per td{padding:10px 6px}#per td button{all:unset;cursor:pointer;font-weight:600;text-decoration:underline}#per td button:focus-visible{outline:2px solid var(--a)}
#per th:first-child,#per td:first-child{background:none;padding-left:0}
[hidden]{display:none!important}
#q{width:100%;font:inherit;padding:11px 12px;border:1px solid var(--l);border-radius:8px;background:var(--c);color:var(--t);margin-bottom:12px}
details{border:1px solid var(--l);border-radius:8px;background:var(--c);margin:8px 0}summary{cursor:pointer;padding:12px;font-weight:600}
summary small{display:block;font-weight:400;color:var(--s)}details details{margin:8px}details details summary{padding:10px 12px}
ul{list-style:none;margin:0;padding:0 12px 10px}li{padding:9px 0;border-top:1px solid var(--l)}
.v{display:grid;grid-template-columns:54px 62px 88px 1fr;gap:6px;margin-top:6px;align-items:stretch}
.v>*{border-radius:6px;padding:7px 6px;text-align:center;font-weight:600;font-size:.92rem;font-variant-numeric:tabular-nums;min-width:0}
.v label,.min{display:flex;flex-direction:column;gap:3px;align-items:center;justify-content:center;font-weight:400;font-size:.78rem}.min{color:var(--s)}.min strong{font-size:1rem;color:var(--t)}
.v input{width:64px;font:600 1rem system-ui,sans-serif;text-align:center;border:1px solid var(--s);border-radius:5px;background:var(--c);color:var(--t);padding:3px}
.v>b{display:grid;place-items:center}
td b{padding:1px 7px;border-radius:5px;font-weight:600}
.a{background:var(--b);color:var(--a)}.m{background:var(--n);color:var(--m)}.r{background:var(--g);color:var(--s)}.z{border:1px dashed var(--l);color:var(--s)}td .r{background:none}
.x{overflow-x:auto;padding:0 12px 12px}table{border-collapse:collapse;font-size:.88rem;white-space:nowrap}th,td{padding:6px 7px;text-align:right;border-top:1px solid var(--l)}
th:first-child,td:first-child{text-align:left;position:sticky;left:0;background:var(--c)}th{color:var(--s);font-weight:500}h3{font-size:.95rem;margin:12px 12px 4px}"""

JS = """const P='cuota|',num=t=>{const n=parseFloat(String(t).replace(',','.'));return n>1&&n<1000?n:null};
const leer=k=>{try{return localStorage.getItem(P+k)}catch(e){return null}},guardar=(k,v)=>{try{v?localStorage.setItem(P+k,v):localStorage.removeItem(P+k)}catch(e){}};
function pinta(li){const p=+li.dataset.p,e=li.querySelector('input'),q=num(e.value),L=e.parentNode,M=li.querySelector('.med');
L.className=q===null?'z':q>=1.2?'a':q>=1.1?'m':'r';let c='r',t='Media: no';
if(p<75){c='r'}else if(q===null){c='z';t='Media: falta cuota'}else{
if(p>=80&&q>=1.2){c='a';t='Media: ideal'}else if(p>=80||q>=1.2){c='m';t='Media: regular'}
if(p/100*q<1&&c!=='r')t+=' (paga poco)'}M.className='med '+c;M.textContent=t}
const todos=[...document.querySelectorAll('li')],por={};todos.forEach(l=>(por[l.dataset.k]??=[]).push(l));
const $=i=>document.getElementById(i);
function perfectos(){const v=new Set(),t=$('tp');t.replaceChildren();todos.forEach(l=>{const k=l.dataset.k;
if(v.has(k)||!l.querySelector('.med').classList.contains('a'))return;v.add(k);const r=t.insertRow();
const b=document.createElement('button');b.type='button';b.textContent=l.dataset.m;const c=r.insertCell();c.append(b,document.createElement('br'),l.dataset.h);
r.insertCell().textContent=l.dataset.o;r.insertCell().textContent=l.dataset.p+'%';const q=num(l.querySelector('input').value);r.insertCell().textContent=q.toFixed(2).replace('.',',')+(l.dataset.p/100*q<1?' (paga poco)':'');
r.onclick=()=>{ver(false);$('q').value='';$('q').oninput({target:$('q')});const d=[...document.querySelectorAll('.p')].find(d=>d.dataset.m===l.dataset.m);d.open=true;
const o=[...d.querySelectorAll('li')].find(x=>x.dataset.k===k);if(o){o.closest('details').open=true;o.scrollIntoView({block:'center'})}else d.scrollIntoView()}});
$('n').textContent=v.size;t.closest('.x').hidden=!v.size;$('nada').hidden=!!v.size}
function ver(s){$('per').hidden=!s;$('fichas').hidden=s;$('bp').setAttribute('aria-expanded',s);$('bp').firstChild.data=s?'Volver a los partidos · perfectos (':'Casos perfectos (';}
$('bp').onclick=()=>{ver($('per').hidden);scrollTo(0,0)};
todos.forEach(l=>{const e=l.querySelector('input'),k=l.dataset.k,g=leer(k);if(g)e.value=g;pinta(l);
e.oninput=()=>{guardar(k,e.value.trim());por[k].forEach(o=>{if(o!==l)o.querySelector('input').value=e.value;pinta(o)});perfectos()}});perfectos();
document.getElementById('q').oninput=e=>{const q=e.target.value.toLowerCase();
document.querySelectorAll('.p').forEach(d=>d.hidden=!d.textContent.toLowerCase().includes(q))}"""


def _clase(p):
    p = round(p, 2)  # el color coincide con el porcentaje que se lee
    return "a" if p >= 0.85 else "m" if p >= 0.75 else "r"


def _opcion(f, o, p):
    """Una apuesta con sus tres colores: porcentaje, cuota real y media (los dos ultimos, en JS)."""
    cuota, casa = f["cuotas"].get(o, (None, "Bet365"))
    clave = f"{f['cuando']:%Y%m%d}|{f['partido']}|{o}"
    nombre = escape(_tildes(o))
    return (f'<li data-k="{escape(clave)}" data-p="{round(p * 100)}" data-m="{escape(f["partido"])}" '
            f'data-h="{f["cuando"]:%d/%m %H:%M}" data-o="{nombre}">{nombre}<div class=v><b class={_clase(p)}>{p:.0%}</b>'
            f'<span class=min>mínimo<strong>{f"{1 / max(p, 0.001):.2f}".replace(".", ",")}</strong></span>'
            f'<label>{casa}<input inputmode=decimal aria-label="Cuota de {nombre}" '
            f'value="{f"{cuota:.2f}".replace(".", ",") if cuota else ""}"></label>'
            f"<b class=med></b></div></li>")


def html(fichas, generado):
    """fichas: [{partido, liga, cuando, secciones, jugadores, cuotas, top}]"""
    cuerpo, faltan = [], []
    for f in sorted(fichas, key=lambda f: f["cuando"]):
        if c := candidatas(f):
            faltan.append(f"<h3>{escape(f['partido'])} <small>{f['cuando']:%d/%m %H:%M}</small></h3><ul>"
                          + "".join(_opcion(f, o, p) for o, p in c) + "</ul>")
    for f in sorted(fichas, key=lambda f: f["cuando"]):
        h = [f"<details class=p data-m=\"{escape(f['partido'])}\"><summary>{escape(f['partido'])}<small>{f['cuando']:%d/%m %H:%M} · "
             f"{escape(f['liga'])}</small></summary>"]
        bloques = [("Lo más claro", f["top"])] + f["secciones"]
        bloques.append(("Jugadores con 75 % o más", [(o, p) for _, o, p in opciones_jugadores(f["jugadores"], 0.745)]))
        for i, (t, filas) in enumerate(bloques):
            if filas:
                h.append(f"<details{'' if i else ' open'}><summary>{escape(t)}</summary><ul>"
                         + "".join(_opcion(f, o, p) for o, p in filas) + "</ul></details>")
        if f["jugadores"]:
            h.append("<details><summary>Todos los jugadores</summary>")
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
<p>Actualizado el {generado:%d/%m/%Y a las %H:%M} (Madrid). Escribe en la casilla la cuota que veas en Bet365 y sale el color de la media. «Mínimo» es la cuota a partir de la cual compensa: la calcula el bot, no es de Bet365.</p>
<p>Media verde: 80 % o más y cuota de 1,20 o más. Amarilla: solo cumple una de las dos (con al menos un 75 %). Gris: el resto.</p>
<button id=bp type=button aria-expanded=false>Casos perfectos (<span id=n>0</span>)</button>
<section id=per hidden><h2>Casos perfectos</h2><p>80 % o más y cuota de 1,20 o más. Toca una fila para abrir su partido. «Paga poco»: a esa cuota se pierde dinero a la larga.</p>
<div class=x><table><thead><tr><th>Partido</th><th>Apuesta</th><th>Prob.</th><th>Cuota</th></tr></thead><tbody id=tp></tbody></table></div>
<p id=nada>Ahora mismo no hay ninguno con las cuotas que están puestas. Rellena las de abajo y aparecerán aquí.</p>
<h2>Les falta la cuota</h2><p>Ya tienen un 80 % o más. Si Bet365 paga 1,20 o más, suben a la tabla.</p>{''.join(faltan)}</section>
<div id=fichas><input id=q type=search placeholder="Busca un equipo o jugador" aria-label="Busca un equipo o jugador">{''.join(cuerpo)}</div></main>
<script>{JS}</script></html>"""
