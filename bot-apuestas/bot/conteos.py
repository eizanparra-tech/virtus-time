"""Probabilidad de contar 'mas de X' o 'menos de X' (corners, tiros, tarjetas, puntos...)."""
import math
from statistics import NormalDist


def distribucion(media, dispersion=1.0, n=90):
    """P(0), P(1)... Poisson, o binomial negativa si la varianza supera a la media."""
    media = max(media, 1e-6)
    if dispersion <= 1.02:
        p = [math.exp(-media)]
        for k in range(1, n):
            p.append(p[-1] * media / k)
        return p
    r, q = media / (dispersion - 1), 1 / dispersion
    p = [q ** r]
    for k in range(1, n):
        p.append(p[-1] * (k - 1 + r) / k * (1 - q))
    return p


def lineas(media, dispersion, minimo):
    """Linea mas exigente (la que mas paga) que mantiene la probabilidad minima.

    Devuelve [(signo, linea, p)] con '+' (mas de) y '-' (menos de), si existen.
    """
    acumulada, mas, menos = 0.0, None, None
    for k, x in enumerate(distribucion(media, dispersion)):
        acumulada += x
        if 1 - acumulada >= minimo:
            mas = ("+", k + 0.5, 1 - acumulada)
        if menos is None and acumulada >= minimo:
            menos = ("-", k + 0.5, min(acumulada, 1.0))
    return [z for z in (mas, menos) if z]


def normal(media, sd, minimo):
    """Igual que `lineas` para marcadores altos (NBA): [('+', linea, p), ('-', linea, p)]."""
    z = NormalDist().inv_cdf(minimo) * sd
    abajo, arriba = math.floor(media - z) - 0.5, math.ceil(media + z) + 0.5
    d = NormalDist(media, sd)
    return [("+", abajo, 1 - d.cdf(abajo)), ("-", arriba, d.cdf(arriba))]


class Dispersion:
    """Varianza/media observada en las predicciones pasadas."""

    def __init__(self):
        self.suma, self.n = 100.0, 100

    def anotar(self, media, real):
        self.suma += (real - media) ** 2 / max(media, 0.1)
        self.n += 1

    @property
    def valor(self):
        return self.suma / self.n
