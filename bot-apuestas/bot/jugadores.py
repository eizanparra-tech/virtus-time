"""Mercados de jugador a partir de sus partidos recientes y de lo que concede el rival."""
import math
from collections import defaultdict, deque

from .conteos import Dispersion, distribucion, lineas

FUTBOL = {"totalShots": "tiros", "shotsOnTarget": "tiros a puerta", "foulsCommitted": "faltas"}
# Sucesos raros: necesitan acercar mas cada jugador a la media (comprobado con el historico)
RAROS = {"totalGoals": 15, "yellowCards": 15, "goalAssists": 15}
FICHA_FUTBOL = {**FUTBOL, "totalGoals": "gol", "yellowCards": "amarilla", "goalAssists": "asistencia"}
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
        k0 = RAROS.get(stat, self.prior)
        base = (sum(x[stat] for x in h) + k0 * s / n) / (len(h) + k0)
        t, k = self.total[stat]
        c = self.concede[rival, stat]
        factor = (sum(c) + self.pr * t / k) / ((len(c) + self.pr) * t / k)
        return base * factor

    def prob_gol(self, jugador, rival):
        """A partir de sus tiros: predice mejor que sus goles, que son muy pocos."""
        mu = 0.0
        for s in ("totalShots", "shotsOnTarget"):
            m = self.esperado(jugador, s, rival)
            if m is None:
                return None
            mu += 0.5 * m * self.media["totalGoals"][0] / self.media[s][0]
        return 1 - math.exp(-mu)

    def al_menos(self, jugador, stat, rival, n):
        """P(llegar a n), o None sin historial."""
        m = self.esperado(jugador, stat, rival)
        return None if m is None else 1 - sum(distribucion(m, self.disp[stat].valor)[:n])

    def predecir(self, jugador, rival, minimo):
        """[(stat, signo, linea, p)]; solo 'mas de', que es lo que ofrecen las casas."""
        out = []
        for s in self.stats:
            m = None if s in RAROS else self.esperado(jugador, s, rival)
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
