"""NBA y tenis (ATP/WTA) desde el marcador publico de ESPN."""
import json
from datetime import datetime

URL = "https://site.api.espn.com/apis/site/v2/sports"


def _json(ruta):
    with open(ruta, encoding="utf-8") as fh:
        return json.load(fh)


def _fecha(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _decimal(americana):
    try:
        x = 100.0 if str(americana).upper() == "EVEN" else float(americana)
    except (TypeError, ValueError):
        return None
    return None if x == 0 else 1 + (x / 100 if x > 0 else 100 / -x)


def nba(rutas):
    vistos = {}
    for r in rutas:
        for ev in _json(r).get("events", []):
            c = ev["competitions"][0]
            e = {x["homeAway"]: x for x in c["competitors"]}
            if "home" not in e or "away" not in e:
                continue
            estado = c["status"]["type"]
            ml = ((c.get("odds") or [None])[0] or {}).get("moneyline") or {}
            q = {k: _decimal(((ml.get(s) or {}).get("close") or {}).get("odds"))
                 for k, s in (("1", "home"), ("2", "away"))}
            anotadores = {}
            for s, x in e.items():
                for g in x.get("leaders") or []:
                    if g["name"] in ("pointsPerGame", "points"):
                        for a in g["leaders"]:
                            anotadores[a["athlete"]["displayName"]] = (s, float(a["value"]))
            vistos[ev["id"]] = {
                "id": ev["id"],
                "fecha": _fecha(ev["date"]), "temporada": ev["season"]["year"],
                "tipo": ev["season"]["type"],
                "local": e["home"]["team"]["displayName"],
                "visitante": e["away"]["team"]["displayName"],
                "neutral": bool(c.get("neutralSite")),
                "puntos": ((int(e["home"]["score"]), int(e["away"]["score"]))
                           if estado.get("completed") and estado["name"] == "STATUS_FINAL" else None),
                "previo": estado["state"] == "pre",
                "cuotas": q if all(q.values()) else None, "anotadores": anotadores}
    return sorted(vistos.values(), key=lambda p: p["fecha"])


def futbol(rutas):
    """[(id, fecha, terminado, previo, local, visitante)]"""
    vistos = {}
    for r in rutas:
        for ev in _json(r).get("events", []):
            t = ev["status"]["type"]
            e = {x["homeAway"]: x["team"]["displayName"] for x in ev["competitions"][0]["competitors"]}
            vistos[ev["id"]] = (ev["id"], _fecha(ev["date"]), bool(t.get("completed")),
                                t["state"] == "pre", e["home"], e["away"])
    return sorted(vistos.values(), key=lambda x: x[1])


def jugadores(resumen):
    """Reduce el resumen de un partido a [{'eq', 'j': [(id, nombre, titular, {stat: valor})]}]."""
    if resumen.get("rosters"):
        return [{"eq": r["team"]["displayName"],
                 "j": [(p["athlete"]["id"], p["athlete"]["displayName"], p.get("starter"),
                        {s["name"]: s.get("value") for s in p.get("stats", [])})
                       for p in r.get("roster", [])]} for r in resumen["rosters"]]
    out = []
    for t in resumen.get("boxscore", {}).get("players", []):
        if t.get("statistics"):
            s = t["statistics"][0]
            out.append({"eq": t["team"]["displayName"],
                        "j": [(a["athlete"]["id"], a["athlete"]["displayName"], a.get("starter"),
                               dict(zip(s["names"], a["stats"]))) for a in s["athletes"] if a.get("stats")]})
    return out


def bajas_nba(ruta):
    """{equipo: {jugadores que figuran como baja}}"""
    return {t["displayName"]: {i["athlete"]["displayName"] for i in t["injuries"]
                               if i.get("status") == "Out"}
            for t in _json(ruta).get("injuries", [])}


def superficie(fecha):
    """Aproximada por calendario: ESPN no publica la superficie."""
    md = (fecha.month, fecha.day)
    return "tierra" if (4, 5) <= md < (6, 9) else "hierba" if (6, 9) <= md < (7, 14) else "dura"


def tenis(rutas):
    """Partidos individuales, sin repetir."""
    vistos = {}
    for r in rutas:
        for ev in _json(r).get("events", []):
            for g in ev.get("groupings", []):
                if g["grouping"].get("slug") not in ("mens-singles", "womens-singles"):
                    continue
                for c in g["competitions"]:
                    js = c.get("competitors", [])
                    nombres = [j.get("athlete", {}).get("displayName") for j in js]
                    if len(js) != 2 or not all(nombres) or "TBD" in nombres:
                        continue
                    f, t = _fecha(c["date"]), c["status"]["type"]
                    gana = [j.get("winner") is True for j in js]
                    vistos[c["id"]] = {
                        "fecha": f, "torneo": ev["name"], "a": nombres[0], "b": nombres[1],
                        "superficie": superficie(f),
                        "sets": c.get("format", {}).get("regulation", {}).get("periods", 3),
                        "ganador": nombres[gana.index(True)]
                        if t.get("completed") and sum(gana) == 1 else None,
                        "parciales": [sum(z.get("winner") is True for z in j.get("linescores", []))
                                      for j in js],
                        "previo": t["state"] == "pre"}
    return sorted(vistos.values(), key=lambda p: p["fecha"])
