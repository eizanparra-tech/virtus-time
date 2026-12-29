"""Mercados de jugador a partir de sus partidos recientes y de lo que concede el rival."""
from collections import defaultdict, deque

from .conteos import Dispersion, lineas

FUTBOL = {"totalShots": "tiros", "shotsOnTarget": "tiros a puerta", "foulsCommitted": "faltas"}
NBA = {"PTS": "puntos", "REB": "rebotes", "AST": "asistencias"}


class ModeloJugadores:
    def __init__(self, stats, ventana=12, minimo_partidos=6, prior=3, prior_rival=8):
        self.stats, self.min_n, self.prior, self.pr = stats, minimo_partidos, prior, prior_rival
        self.hist = defaultdict(lambda: deque(maxlen=ventana))  # jugador -> [{stat: valor}]
        self.ficha = {}                                         # jugador -> (nombre, equipo)
        self.concede = defaultdict(lambda: deque(maxlen=ventana))  # (rival, stat) -> totales
        self.total = defaultdict(lambda: [0.0, 0])
        self.media = defaultdict(lambda: [0.0, 0])
        self.disp = defaultdict(Dispersion)
        self.ultimo = {}                                        # equipo -> titulares ultimo partido

    def esperado(self, jugador, stat, rival):
        h = self.hist[jugador]
        if len(h) < self.min_n:
            return None
        s, n = self.media[stat]
        base = (sum(x[stat] for x in h) + self.prior * s / n) / (len(h) + self.prior)
        t, k = self.total[stat]
        c = self.concede[rival, stat]
        factor = (sum(c) + self.pr * t / k) / ((len(c) + self.pr) * t / k)
        return base * factor

    def predecir(self, jugador, rival, minimo):
        """[(stat, signo, linea, p)]; solo 'mas de', que es lo que ofrecen las casas."""
        out = []
        for s in self.stats:
            m = self.esperado(jugador, s, rival)
            if m:
                out += [(s, *z) for z in lineas(m, self.disp[s].valor, minimo) if z[0] == "+"]
        return out

    def actualizar(self, partido):
        """partido: [{'eq', 'j': [(id, nombre, titular, {stat: valor})]}, x2]"""
        if len(partido) != 2:
            return
        for yo, otro in (partido, partido[::-1]):
            tit = [j for j in yo["j"] if j[2]]
            for i, _, _, v in tit:
                for s in self.stats:
                    m = self.esperado(i, s, otro["eq"])
                    if m:
                        self.disp[s].anotar(m, v[s])
            for i, nombre, _, v in tit:
                self.hist[i].append(v)
                self.ficha[i] = (nombre, yo["eq"])
                for s in self.stats:
                    self.media[s][0] += v[s]
                    self.media[s][1] += 1
            for s in self.stats:
                t = sum(j[3].get(s, 0) for j in yo["j"])
                self.concede[otro["eq"], s].append(t)
                self.total[s][0] += t
                self.total[s][1] += 1
            self.ultimo[yo["eq"]] = [j[0] for j in tit]


def limpiar(partido, stats):
    """Pasa los valores a numero y descarta jugadores sin datos."""
    out = []
    for e in partido:
        js = []
        for i, nombre, titular, v in e["j"]:
            try:
                js.append((i, nombre, bool(titular), {s: float(v[s]) for s in stats}))
            except (KeyError, TypeError, ValueError):
                continue
        out.append({"eq": e["eq"], "j": js})
    return out
