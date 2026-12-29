import random
import unittest
from datetime import date, timedelta

from bot.combinadas import combinar, mejores_del_dia
from bot.elo import EloBaloncesto, EloTenis, _a_cinco_sets
from bot.futbol import ModeloFutbol
from bot.seleccion import sin_margen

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


class Combinadas(unittest.TestCase):
    def test_no_repite_partido_y_multiplica(self):
        ps = [{"partido": x, "p": .8, "cuota": 1.2} for x in ("a", "a", "b")]
        cs = combinar(ps)
        self.assertTrue(cs)
        for c in cs:
            self.assertEqual(len({x["partido"] for x in c["patas"]}), len(c["patas"]))
            self.assertAlmostEqual(c["p"], .64)
            self.assertAlmostEqual(c["cuota"], 1.44)

    def test_maximo_diario_y_cuota_minima(self):
        ps = [{"partido": x, "p": p, "cuota": 1.2} for x, p in (("a", .6), ("a", .9), ("b", .7), ("c", .8))]
        self.assertEqual([x["p"] for x in mejores_del_dia(ps, 2)], [.9, .8])
        self.assertEqual(combinar(ps, patas=(2,), cuota_min=1.5), [])


if __name__ == "__main__":
    unittest.main()
