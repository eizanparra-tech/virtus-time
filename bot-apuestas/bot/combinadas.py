"""Combinadas a partir de picks de partidos distintos."""
import math
from itertools import combinations


def mejores_del_dia(picks, maximo):
    """Los mas probables, uno por partido como mucho."""
    out = []
    for x in sorted(picks, key=lambda x: -x["p"]):
        if len(out) < maximo and all(x["partido"] != y["partido"] for y in out):
            out.append(x)
    return out


def combinar(picks, patas=(2, 3), p_min=0.55, cuota_min=1.0, maximo=3, candidatos=12):
    """Combinadas mas probables. Cada pick: dict con partido, p y cuota.

    La probabilidad es el producto, valido porque nunca repite partido.
    """
    base = sorted(picks, key=lambda x: -x["p"])[:candidatos]
    out = []
    for n in patas:
        grupo = []
        for c in combinations(base, n):
            if len({x["partido"] for x in c}) < n:
                continue
            p = math.prod(x["p"] for x in c)
            q = math.prod(x["cuota"] for x in c)
            if p >= p_min and q >= cuota_min:
                grupo.append({"patas": c, "p": p, "cuota": q, "valor": p * q - 1})
        out += sorted(grupo, key=lambda x: -x["p"])[:maximo]
    return out
