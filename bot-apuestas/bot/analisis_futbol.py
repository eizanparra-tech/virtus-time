"""Todos los mercados de equipo de un partido de futbol, solo con estadisticas (sin cuotas)."""
from .conteos import lineas
from .futbol import MAX_GOLES, MERCADOS, ModeloFutbol

STATS = {"S": "tiros", "ST": "tiros a puerta", "C": "corners", "Y": "amarillas"}
# Varianza/media fuera de muestra, temporada 2025-26: (total, local, visitante)
DISPERSION = {'S': (1.32, 1.67, 1.66), 'ST': (1.12, 1.17, 1.23), 'C': (1.2, 1.49, 1.49), 'Y': (1.05, 0.91, 0.9)}
# Mercados que en el historico acertaban bastante menos de lo previsto.
EXCLUIDOS = {"-2.5", "-1.5", "-0.5"}


class AnalisisLiga:
    def __init__(self, filas, hoy):
        f = [x for x in filas if x["fecha"] < hoy]
        tiros = [x for x in f if x["ST"]]
        st = sum(sum(x["ST"]) for x in tiros)
        c = sum(sum(x["goles"]) for x in tiros) / st if st else 0
        # Mitad goles, mitad tiros a puerta: predice mejor que los goles solos.
        mezcla = lambda x, i: (0.5 * x["goles"][i] + 0.5 * c * x["ST"][i]) if x["ST"] else x["goles"][i]
        self.goles = self._modelo([(x, mezcla(x, 0), mezcla(x, 1)) for x in f], hoy)
        self.stats = {s: self._modelo([(x, *x[s]) for x in f if x[s]], hoy) for s in STATS}

    @staticmethod
    def _modelo(ps, hoy):
        if len(ps) < 60:
            return None
        return ModeloFutbol().ajustar([(x["fecha"], x["local"], x["visitante"], a, b)
                                       for x, a, b in ps], hoy)

    @staticmethod
    def _vale(m, l, v):
        return m and all(e in m.idx and m.muestra[m.idx[e]] >= 5 for e in (l, v))

    def esperado(self, l, v):
        """Resumen legible: lo que el historico de ambos equipos hace esperar."""
        out = []
        for nombre, m in [("goles", self.goles)] + [(STATS[s], self.stats[s]) for s in ("ST", "C", "Y")]:
            if self._vale(m, l, v):
                a, b = m.goles_esperados(l, v)
                out.append(f"{nombre} {a:.1f}-{b:.1f}".replace(".", ","))
        return "; ".join(out)

    def opciones(self, l, v, minimos=(0.6, 0.7, 0.85)):
        """[(clave, probabilidad)] de todo lo que supera el minimo mas bajo."""
        out = {}
        if self._vale(self.goles, l, v):
            for k, p in self.goles.predecir(l, v).items():
                if k not in EXCLUIDOS and p >= min(minimos):
                    out["goles", k] = p
        for s, m in self.stats.items():
            if not self._vale(m, l, v):
                continue
            a, b = m.goles_esperados(l, v)
            for lado, media, d in zip("TLV", (a + b, a, b), DISPERSION[s]):
                for q in minimos:
                    for signo, linea, p in lineas(media, d, q):
                        if not (s == "S" and signo == "-"):
                            out[s, lado, signo, linea] = p
        return list(out.items())


def acierta(clave, f):
    """True/False segun el resultado real, o None si falta el dato."""
    if clave[0] == "goles":
        a, b = (min(g, MAX_GOLES) for g in f["goles"])
        return bool(MERCADOS[clave[1]][a, b])
    s, lado, signo, linea = clave
    if not f[s]:
        return None
    x = {"T": sum(f[s]), "L": f[s][0], "V": f[s][1]}[lado]
    return x > linea if signo == "+" else x < linea


def texto(clave, l, v):
    n = lambda x: x.replace(".", ",")
    masmenos = lambda x: ("mas de " if x[0] == "+" else "menos de ") + n(x[1:])
    if clave[0] != "goles":
        s, lado, signo, linea = clave
        quien = {"T": "", "L": f" de {l}", "V": f" de {v}"}[lado]
        return f"{masmenos(signo + str(linea))} {STATS[s]}{quien}"
    k = clave[1]
    fijos = {"1": f"gana {l}", "2": f"gana {v}", "X": "empate", "1X": f"{l} gana o empata",
             "X2": f"{v} gana o empata", "12": "no hay empate",
             "ambos_marcan": "marcan los dos", "no_ambos_marcan": "no marcan los dos"}
    if k in fijos:
        return fijos[k]
    if " y " in k:
        a, b = k.split(" y ")
        return f"{fijos[a]} y {masmenos(b)} goles"
    if k[0] in "+-":
        return f"{masmenos(k)} goles"
    if k.startswith("goles"):
        return f"entre {k[6:].replace('-', ' y ')} goles en total"
    e = l if k[0] == "L" else v
    if "marca" in k:
        return f"{e} marca {masmenos(k.split()[-1])} goles"
    if "handicap" in k:
        return f"{e} con handicap {n(k.split()[-1])}"
    return f"{e} gana por 1 o 2 goles"
