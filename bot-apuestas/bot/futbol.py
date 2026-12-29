"""Modelo de futbol: goles Poisson con ataque/defensa por equipo y correccion Dixon-Coles.

Partido = (fecha: date, local, visitante, goles_local, goles_visitante)
"""
import math
from collections import defaultdict

import numpy as np

MAX_GOLES = 10


class ModeloFutbol:
    def __init__(self, semivida=300, regresion=3.0, rho=-0.05, peso_h2h=0.0):
        self.semivida = semivida      # dias para que un partido pese la mitad
        self.regresion = regresion    # partidos "ficticios" de equipo medio
        self.rho = rho                # correccion de marcadores bajos
        self.peso_h2h = peso_h2h      # 0 = ignorar duelos directos

    def ajustar(self, partidos, hoy):
        """Usa SOLO partidos anteriores a `hoy`."""
        ps = [p for p in partidos if p[0] < hoy]
        if not ps:
            raise ValueError("No hay partidos anteriores a la fecha")
        self.idx = {e: i for i, e in enumerate(sorted({x for p in ps for x in p[1:3]}))}
        n = len(self.idx)
        l = np.array([self.idx[p[1]] for p in ps])
        v = np.array([self.idx[p[2]] for p in ps])
        gl = np.array([p[3] for p in ps], float)
        gv = np.array([p[4] for p in ps], float)
        w = 0.5 ** (np.array([(hoy - p[0]).days for p in ps]) / self.semivida)
        ml, mv = (w @ gl) / w.sum(), (w @ gv) / w.sum()
        ml, mv = max(ml, 0.1), max(mv, 0.1)
        at, de, k = np.ones(n), np.ones(n), self.regresion * (ml + mv) / 2
        suma = lambda i, x: np.bincount(i, x, n)
        for _ in range(30):
            at = (suma(l, w * gl) + suma(v, w * gv) + k) / (
                suma(l, w * ml * de[v]) + suma(v, w * mv * de[l]) + k)
            de = (suma(v, w * gl) + suma(l, w * gv) + k) / (
                suma(v, w * ml * at[l]) + suma(l, w * mv * at[v]) + k)
        self.at, self.de, self.ml, self.mv = at, de, ml, mv
        self.muestra = suma(l, w) + suma(v, w)
        self.h2h = defaultdict(list)
        for p, wi in zip(ps, w):
            self.h2h[frozenset(p[1:3])].append((p, wi))
        return self

    def goles_esperados(self, local, visitante, ataque_local=1.0, ataque_visitante=1.0):
        """`ataque_*`: factor por bajas (1 = plantilla completa)."""
        i, j = self.idx[local], self.idx[visitante]
        a = self.ml * self.at[i] * self.de[j]
        b = self.mv * self.at[j] * self.de[i]
        if self.peso_h2h:
            # Diferencia de goles sobre lo esperado en sus duelos, muy encogida.
            exceso = peso = 0.0
            for (_, h, _a, gh, ga), w in self.h2h.get(frozenset((local, visitante)), []):
                hi, vi = self.idx[h], self.idx[_a]
                e = (gh - ga) - (self.ml * self.at[hi] * self.de[vi]
                                 - self.mv * self.at[vi] * self.de[hi])
                exceso += w * (e if h == local else -e)
                peso += w
            aj = self.peso_h2h * exceso / (peso + 6) / 2
            a, b = max(a + aj, 0.1), max(b - aj, 0.1)
        return a * ataque_local, b * ataque_visitante

    def matriz(self, local, visitante, **bajas):
        """matriz[i, j] = probabilidad de que el partido acabe i-j."""
        a, b = self.goles_esperados(local, visitante, **bajas)
        g = np.arange(MAX_GOLES + 1)
        fact = np.array([math.factorial(x) for x in g], float)
        m = np.outer(np.exp(-a) * a ** g / fact, np.exp(-b) * b ** g / fact)
        r = self.rho
        m[0, 0] *= 1 - a * b * r
        m[0, 1] *= 1 + a * r
        m[1, 0] *= 1 + b * r
        m[1, 1] *= 1 - r
        return m / m.sum()

    def predecir(self, local, visitante, **bajas):
        m = self.matriz(local, visitante, **bajas)
        return {k: float(m[mask].sum()) for k, mask in MERCADOS.items()}


def _mercados():
    """{clave: marcadores con los que se gana}. L y V se cambian luego por los equipos."""
    h, a = np.indices((MAX_GOLES + 1, MAX_GOLES + 1))
    t, d = h + a, h - a
    r = {"1": d > 0, "X": d == 0, "2": d < 0, "1X": d >= 0, "X2": d <= 0, "12": d != 0,
         "ambos_marcan": (h > 0) & (a > 0), "no_ambos_marcan": (h == 0) | (a == 0),
         "goles 1-3": (t >= 1) & (t <= 3), "goles 2-4": (t >= 2) & (t <= 4)}
    for x in (0.5, 1.5, 2.5, 3.5, 4.5, 5.5):
        r[f"+{x}"], r[f"-{x}"] = t > x, t < x
    for q, g, dif in (("L", h, d), ("V", a, -d)):
        for x in (0.5, 1.5, 2.5):
            r[f"{q} marca +{x}"], r[f"{q} marca -{x}"] = g > x, g < x
        for x in (-2.5, -1.5, 1.5, 2.5):
            r[f"{q} handicap {x:+}"] = dif + x > 0
        r[f"{q} gana por 1 o 2"] = (dif == 1) | (dif == 2)
    # Crear apuesta: conjunta exacta, porque las dos partes dependen entre si.
    for q, no_pierde in (("1X", d >= 0), ("X2", d <= 0)):
        r[f"{q} y +1.5"], r[f"{q} y -4.5"] = no_pierde & (t > 1.5), no_pierde & (t < 4.5)
    return r


MERCADOS = _mercados()
