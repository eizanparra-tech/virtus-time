"""Examen del futbol con cuotas reales de Bet365: python -m bot.validar

Necesita haber ejecutado antes `python -m bot`, que descarga el historico.
"""
import math
import os
from collections import defaultdict

from .__main__ import RAIZ
from .datos_futbol import historico
from .seleccion import sin_margen


def linea(nombre, apuestas):
    n = len(apuestas)
    if n:
        rent = [ok * c - 1 for ok, c in apuestas]
        media = sum(rent) / n
        error = 2 * (sum((r - media) ** 2 for r in rent) / n) ** 0.5 / n ** 0.5
        print(f"  {nombre}: {n} apuestas, acierto {sum(ok for ok, _ in apuestas) / n:.1%}, "
              f"cuota media {sum(c for _, c in apuestas) / n:.2f}, "
              f"rentabilidad {media:+.1%} (margen de error +-{error:.1%})")


def main():
    filas = [f for v in historico(os.path.join(RAIZ, "futbol")).values() for f in v if f["1x2"]]
    print(f"{len(filas)} partidos con cuota de Bet365")
    diario, reserva = defaultdict(list), defaultdict(list)
    for f in filas:
        a, b = f["goles"]
        gana = {"1": a > b, "2": b > a, "+2.5": a + b > 2, "-2.5": a + b < 3}
        opciones = [(p, gana[k], q[k]) for q in (f["1x2"], f["goles25"]) if q
                    for k, p in sin_margen(q).items() if k in gana]
        normal = [x for x in opciones if x[0] >= 0.6 and x[2] >= 1.5]
        baja = [x for x in opciones if x[0] >= 0.7 and x[2] >= 1.25]
        if normal:
            diario[f["fecha"]].append(max(normal))
        if baja:
            reserva[f["fecha"]].append(max(baja))
    print("Modo por defecto: hasta 3 al dia, cuota >= 1,50 y probabilidad >= 60%")
    linea("simples", [x[1:] for v in diario.values() for x in sorted(v, reverse=True)[:3]])
    linea("reserva (dias sin nada; cuota >= 1,25 y 70%)",
          [x[1:] for d, v in reserva.items() if d not in diario for x in sorted(v, reverse=True)[:3]])
    linea("cuota >= 1,25 y 70%, todos los dias",
          [x[1:] for v in reserva.values() for x in sorted(v, reverse=True)[:3]])
    print(f"Dias con pick normal: {len(diario)}; solo con reserva: {len(set(reserva) - set(diario))}; "
          f"dias con partidos: {len({f['fecha'] for f in filas})}")
    for minimo in (0.6, 0.7, 0.75, 0.8):
        dias = defaultdict(list)
        for f in filas:
            a, b = f["goles"]
            for k, ok in (("1", a > b), ("2", b > a)):
                p = sin_margen(f["1x2"])[k]
                if p >= minimo:
                    dias[f["fecha"]].append((p, ok, f["1x2"][k]))
        print(f"Probabilidad minima {minimo:.0%}")
        linea("simples", [x[1:] for v in dias.values() for x in v])
        for n in (2, 3):
            grupos = [sorted(v, reverse=True)[:n] for v in dias.values() if len(v) >= n]
            linea(f"combinada de {n}", [(all(x[1] for x in g), math.prod(x[2] for x in g))
                                        for g in grupos])


if __name__ == "__main__":
    main()
