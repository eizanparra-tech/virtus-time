"""Modelos Elo: baloncesto (con margen de puntos) y tenis (con superficie)."""
import math
from collections import defaultdict


def prob(diferencia):
    return 1 / (1 + 10 ** (-diferencia / 400))


def templar(p, escala):
    """Acerca p al 50 % (escala < 1) para corregir el exceso de confianza del Elo."""
    a, b = p ** escala, (1 - p) ** escala
    return a / (a + b)


class EloBaloncesto:
    PUNTOS_ELO = 28  # 1 punto de marcador ~ 28 puntos Elo

    def __init__(self, k=20, campo=70, regresion=0.25, escala=1.0):
        self.k, self.campo, self.regresion, self.escala = k, campo, regresion, escala
        self.r = defaultdict(lambda: 1500.0)
        self.n = defaultdict(int)

    def nueva_temporada(self):
        for e in self.r:
            self.r[e] += self.regresion * (1500 - self.r[e])

    def predecir(self, local, visitante, bajas_local=0.0, bajas_visitante=0.0, neutral=False):
        """`bajas_*`: puntos por partido que pierde el equipo por lesiones."""
        d = (self.r[local] - self.r[visitante] + (0 if neutral else self.campo)
             - self.PUNTOS_ELO * (bajas_local - bajas_visitante))
        p = templar(prob(d), self.escala)
        return {"1": p, "2": 1 - p}

    def actualizar(self, local, visitante, pl, pv, neutral=False):
        d = self.r[local] - self.r[visitante] + (0 if neutral else self.campo)
        dg = d if pl > pv else -d
        # Las palizas cuentan mas, pero menos si ya se esperaban.
        mult = (abs(pl - pv) + 3) ** 0.8 / max(7.5 + 0.006 * dg, 1)
        c = self.k * mult * ((pl > pv) - prob(d))
        self.r[local] += c
        self.r[visitante] -= c
        self.n[local] += 1
        self.n[visitante] += 1


class EloTenis:
    def __init__(self, peso_superficie=0.3, peso_h2h=15, escala=1.0):
        self.ps, self.ph, self.escala = peso_superficie, peso_h2h, escala
        self.r = defaultdict(lambda: 1500.0)
        self.rs = defaultdict(lambda: 1500.0)
        self.n = defaultdict(int)
        self.ns = defaultdict(int)
        self.h2h = defaultdict(int)

    def predecir(self, a, b, superficie, al_mejor_de=3):
        d = ((1 - self.ps) * (self.r[a] - self.r[b])
             + self.ps * (self.rs[a, superficie] - self.rs[b, superficie]))
        dif = self.h2h[a, b] - self.h2h[b, a]
        d += self.ph * math.copysign(math.log1p(abs(dif)), dif) if dif else 0
        p = prob(d)
        if al_mejor_de == 5:
            p = _a_cinco_sets(p)
        p = templar(p, self.escala)
        return {"1": p, "2": 1 - p}

    def actualizar(self, ganador, perdedor, superficie):
        k = lambda n: 250 / (n + 5) ** 0.4
        g, p, s = ganador, perdedor, superficie
        e = 1 - prob(self.r[g] - self.r[p])
        es = 1 - prob(self.rs[g, s] - self.rs[p, s])
        self.r[g] += k(self.n[g]) * e
        self.r[p] -= k(self.n[p]) * e
        self.rs[g, s] += k(self.ns[g, s]) * es
        self.rs[p, s] -= k(self.ns[p, s]) * es
        for x in (g, p):
            self.n[x] += 1
            self.ns[x, s] += 1
        self.h2h[g, p] += 1


def _a_cinco_sets(p3):
    """Pasa la probabilidad al mejor de 3 a la equivalente al mejor de 5."""
    s = prob_set(p3)
    return s ** 3 * (10 - 15 * s + 6 * s * s)


def prob_set(p, al_mejor_de=3):
    """Probabilidad de ganar un set que corresponde a ganar el partido con probabilidad p."""
    lo, hi = 0.0, 1.0
    for _ in range(40):
        s = (lo + hi) / 2
        gana = s * s * (3 - 2 * s) if al_mejor_de == 3 else s ** 3 * (10 - 15 * s + 6 * s * s)
        lo, hi = (s, hi) if gana < p else (lo, s)
    return s


def sets(p, irregularidad=0.06):
    """Mercados de sets al mejor de 3. `irregularidad` recoge los dias buenos y malos:
    en la realidad hay mas 2-0 de los que saldrian con sets independientes."""
    s = prob_set(p)
    return {"a": 1 - (1 - s) ** 2 - irregularidad, "b": 1 - s ** 2 - irregularidad,
            "dos": s ** 2 + (1 - s) ** 2 + 2 * irregularidad}
