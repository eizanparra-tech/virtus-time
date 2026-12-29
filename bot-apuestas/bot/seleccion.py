"""Probabilidades a partir de cuotas."""


def sin_margen(cuotas):
    """Probabilidades implicitas de un mercado completo y excluyente (p. ej. 1/X/2)."""
    if any(c <= 1 for c in cuotas.values()):
        raise ValueError("Las cuotas decimales deben ser mayores que 1")
    inv = {k: 1 / c for k, c in cuotas.items()}
    t = sum(inv.values())
    if t < 0.97:
        raise ValueError("Mercado incompleto: faltan opciones")
    return {k: x / t for k, x in inv.items()}
