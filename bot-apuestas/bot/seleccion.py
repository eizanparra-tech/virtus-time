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


def bien_pagadas(mercados, consenso=0.65, cuota_min=1.40, cuota_max=1.65):
    """[(clave, cuota Bet365, probabilidad)] donde Bet365 paga >= 1,40 algo que el conjunto
    de las casas ve claro. Es la unica senal que mejoro el acierto a estas cuotas."""
    out = []
    for bet, media in mercados:
        p = sin_margen(media)
        out += [(k, c, p[k]) for k, c in bet.items()
                if cuota_min <= c <= cuota_max and p[k] >= consenso]
    return sorted(out, key=lambda x: -x[2])


# Un pick es un dict con: deporte, partido, grupo, fuente, familia, opcion, p, cuota (o None)...

def _compatibles(x, elegidos):
    """Ni el mismo partido ni, si vienen de fuentes distintas, la misma liga y hora
    (cada fuente escribe los nombres a su manera y podria ser el mismo partido)."""
    return all(x["partido"] != y["partido"]
               and not (x["grupo"] == y["grupo"] and x["fuente"] != y["fuente"]) for y in elegidos)


def _paga(x, cuota_min):
    return x["cuota"] is None or x["cuota"] >= cuota_min


def simples(picks, cuota_min, p_min, maximo=3):
    """Los mas probables cuya cuota justa (1/p) llega a `cuota_min`, variando de mercado.

    Primero el mejor de cada deporte y despues se completa hasta `maximo`.
    """
    out = []
    buenos = [x for x in sorted(picks, key=lambda x: -x["p"])
              if p_min <= x["p"] <= 1 / cuota_min and _paga(x, cuota_min)]
    for un_por_deporte in (True, False):
        for x in buenos:
            if (len(out) < maximo and _compatibles(x, out)
                    and x["familia"] not in {y["familia"] for y in out}
                    and not (un_por_deporte and x["deporte"] in
                             {y["deporte"] for y in out})):
                out.append(x)
    return sorted(out, key=lambda x: -x["p"])


def combinada(picks, p_max, p_min, cuota_min, patas_max):
    """Suma patas de partidos distintos, de mas a menos probable, hasta llegar a `cuota_min`."""
    patas, p, usos = [], 1.0, {}
    for x in sorted(picks, key=lambda x: -x["p"]):
        if not p_min <= x["p"] <= p_max or not _paga(x, 1.05) or not _compatibles(x, patas):
            continue
        if usos.get(x["familia"], 0) >= 2:
            continue
        patas.append(x)
        usos[x["familia"]] = usos.get(x["familia"], 0) + 1
        p *= x["p"]
        if 1 / p >= cuota_min:
            return {"patas": patas, "p": p} if len(patas) > 1 else None
        if len(patas) == patas_max:
            return None
    return None


def segura(picks):
    return combinada(picks, 0.90, 0.80, 1.5, 5)


def dificil(picks):
    return combinada(picks, 0.75, 0.62, 5.0, 8)
