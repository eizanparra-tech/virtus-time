import random
import unittest
from datetime import date, timedelta

from bot.analisis_futbol import acierta, texto
from bot.conteos import lineas, normal
from bot.elo import EloBaloncesto, EloTenis, _a_cinco_sets
from bot.ficha import _clase, candidatas, emparejar, html, lo_mas_claro
from bot.futbol import MERCADOS, ModeloFutbol
from bot.seleccion import bien_pagadas, mismo_partido, por_partido, segura, simples, sin_margen

D = date(2026, 1, 1)
LIGA = [(D + timedelta(i), *p) for i, p in enumerate(
    [("A", "B", 3, 0), ("B", "C", 1, 1), ("C", "A", 0, 2), ("B", "A", 0, 1)] * 5)]


class Futbol(unittest.TestCase):
    def test_probabilidades(self):
        p = ModeloFutbol().ajustar(LIGA, D + timedelta(30)).predecir("A", "B")
        self.assertAlmostEqual(p["1"] + p["X"] + p["2"], 1)
        self.assertGreater(p["1"], 0.6)

    def test_no_mira_el_futuro(self):
        hoy = D + timedelta(12)
        a = ModeloFutbol().ajustar(LIGA, hoy).predecir("A", "B")
        b = ModeloFutbol().ajustar(LIGA + [(hoy, "B", "A", 9, 0)], hoy).predecir("A", "B")
        self.assertEqual(a, b)

    def test_bajas_restan(self):
        m = ModeloFutbol().ajustar(LIGA, D + timedelta(30))
        self.assertLess(m.predecir("A", "B", ataque_local=0.7)["1"], m.predecir("A", "B")["1"])


class Elo(unittest.TestCase):
    def test_baloncesto_aprende_y_bajas(self):
        random.seed(1)
        m = EloBaloncesto()
        for _ in range(60):
            m.actualizar("A", "B", 100 + random.randint(0, 15), 95)
            m.actualizar("B", "A", 95, 100 + random.randint(0, 15))
        p = m.predecir("A", "B")["1"]
        self.assertGreater(p, 0.7)
        self.assertLess(m.predecir("A", "B", bajas_local=8)["1"], p)

    def test_tenis_superficie(self):
        m = EloTenis()
        for _ in range(20):
            m.actualizar("A", "B", "tierra")
            m.actualizar("B", "A", "hierba")
        self.assertGreater(m.predecir("A", "B", "tierra")["1"], m.predecir("A", "B", "hierba")["1"])

    def test_cinco_sets_favorece_al_favorito(self):
        self.assertAlmostEqual(_a_cinco_sets(0.5), 0.5)
        self.assertGreater(_a_cinco_sets(0.7), 0.7)


class Seleccion(unittest.TestCase):
    def test_margen(self):
        self.assertAlmostEqual(sum(sin_margen({"1": 1.9, "2": 1.9}).values()), 1)
        with self.assertRaises(ValueError):
            sin_margen({"1": 2.0, "X": 3.5})


def P(partido, p, familia="x", cuota=None, grupo=None, fuente="fd", deporte="Futbol"):
    return {"deporte": deporte, "partido": partido, "p": p, "familia": familia, "cuota": cuota,
            "grupo": grupo or partido, "fuente": fuente}


class Elegir(unittest.TestCase):
    def test_simples(self):
        ps = [P("a", .66), P("a", .65, "y"), P("b", .64, "y"), P("c", .9, "z"), P("d", .63, "w", 1.3)]
        self.assertEqual([x["partido"] for x in simples(ps, 1.5, .6)], ["a", "b"])

    def test_bien_pagadas(self):
        m = [({"1": 1.45, "X": 4.6, "2": 7.0}, {"1": 1.40, "X": 4.8, "2": 7.6})]
        self.assertEqual([x[:2] for x in bien_pagadas(m)], [("1", 1.45)])
        self.assertEqual(bien_pagadas([({"1": 1.3, "2": 3.4}, {"1": 1.3, "2": 3.4})]), [])

    def test_mismo_partido(self):
        ps = [P("a", .88, "goles", grupo=1), P("a", .86, "C", grupo=1),
              P("A.", .871, "jugador tiros", grupo=1, fuente="espn")]
        c, = mismo_partido(ps)
        self.assertEqual([x["familia"] for x in c["patas"]], ["goles", "jugador tiros"])
        # Dos partidos a la misma hora: no se mezcla el jugador con ninguno
        c, = mismo_partido(ps + [P("b", .9, "goles", grupo=1)])
        self.assertEqual([x["familia"] for x in c["patas"]], ["goles", "C"])

    def test_una_por_partido(self):
        ps = [P("a", .79), P("a", .78, "y"), P("a", .95, "z"), P("b", .76)]
        self.assertEqual([(x["partido"], x["p"]) for x in por_partido(ps)], [("a", .79), ("b", .76)])

    def test_un_pick_por_deporte(self):
        ps = [P(x, .66 - i / 1000, x) for i, x in enumerate("abcd")]
        ps.append(P("t", .61, "t", deporte="Tenis"))
        self.assertIn("t", [x["partido"] for x in simples(ps, 1.5, .6)])

    def test_combinada_sin_repetir_partido(self):
        c = segura([P("a", .85), P("a", .84, "y"), P("b", .83, "y"), P("c", .82, "z")])
        self.assertEqual([x["partido"] for x in c["patas"]], ["a", "b", "c"])
        self.assertAlmostEqual(c["p"], .85 * .83 * .82)

    def test_mismo_partido_con_nombres_distintos(self):
        ps = [P("Ath Bilbao - Betis", .66, grupo=1), P("Athletic - Real Betis", .65, "y", grupo=1, fuente="espn")]
        self.assertEqual(len(simples(ps, 1.5, .6)), 1)


class Ficha(unittest.TestCase):
    def test_emparejar(self):
        c = [("Man United", "Sunderland"), ("Nott'm Forest", "Leeds"), ("Betis", "Ath Bilbao")]
        self.assertEqual(emparejar(("Manchester United", "Sunderland"), c), c[0])
        self.assertEqual(emparejar(("Nottingham Forest", "Leeds United"), c), c[1])
        self.assertEqual(emparejar(("Real Betis", "Athletic Club"), c), c[2])
        self.assertIsNone(emparejar(("Fulham", "Arsenal"), c))

    def test_lo_mas_claro(self):
        s = [("Goles", [("a", .95), ("b", .8), ("c", .72)]), ("X", [("d", .5)])]
        j = [("Eq", ["Tiros 1+", "2+", "Gol"], [("Pepe", [.93, .75, .2])])]
        self.assertEqual(lo_mas_claro(s, j), [("b", .8), ("Pepe (Eq): Tiros 2+", .75)])

    def test_candidatas(self):
        f = {"secciones": [("Goles", [("a", .97), ("b", .81), ("c", .79)]), ("Gana", [("d", .88)])],
             "jugadores": [], "cuotas": {"d": (1.1, "Bet365")}}
        self.assertEqual(candidatas(f), [("b", .81)])

    def test_colores(self):
        self.assertEqual([_clase(p) for p in (.9, .85, .846, .84, .75, .74, .3)], list("aaammrr"))

    def test_html_escapa(self):
        f = {"partido": "<b>A", "liga": "x", "cuando": D, "secciones": [("t", [("o", .5)])], "jugadores": [], "top": [],
             "cuotas": {"o": (1.5, "Bet365")}}
        self.assertNotIn("<b>A", html([f], D))
        self.assertIn('value="1,50"', html([f], D))
        self.assertIn("mínimo<strong>2,00", html([f], D))


class Mercados(unittest.TestCase):
    def test_marcador(self):
        f = {"goles": (2, 0), "C": (7, 2), "Y": None}
        for k, ok in (("L gana por 1 o 2", True), ("L handicap -1.5", True), ("L handicap -2.5", False),
                      ("+0.5", True), ("-4.5", True), ("V handicap +1.5", False), ("ambos_marcan", False)):
            self.assertEqual(acierta(("goles", k), f), ok, k)
        self.assertTrue(acierta(("C", "T", "+", 8.5), f))
        self.assertIsNone(acierta(("Y", "T", "+", 2.5), f))

    def test_textos(self):
        self.assertEqual(texto(("goles", "L gana por 1 o 2"), "Atleti", "B"), "Atleti gana por 1 o 2 goles")
        self.assertEqual(texto(("C", "V", "-", 6.5), "A", "B"), "menos de 6,5 corners de B")
        for k in MERCADOS:
            self.assertTrue(texto(("goles", k), "A", "B"))

    def test_lineas(self):
        for q in (.6, .8):
            for _, _, p in lineas(9.5, 1.2, q) + normal(220, 19, q):
                self.assertGreaterEqual(p, q)


if __name__ == "__main__":
    unittest.main()
