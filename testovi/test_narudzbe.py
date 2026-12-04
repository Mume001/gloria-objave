import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import narudzbe  # noqa: E402


class TestNarudzbe(unittest.TestCase):
    def test_datum(self):
        self.assertEqual(narudzbe.datum("13.7.2026"), date(2026, 7, 13))
        self.assertEqual(narudzbe.datum("04.07.2026"), date(2026, 7, 4))
        self.assertIsNone(narudzbe.datum("datum"))
        self.assertIsNone(narudzbe.datum(""))

    def test_cijena(self):
        self.assertEqual(narudzbe.cijena("45"), 45.0)
        self.assertEqual(narudzbe.cijena("3600 din"), 3600.0)
        self.assertEqual(narudzbe.cijena(""), 0.0)

    def test_zbir(self):
        d = [date(2026, 12, 3), date(2026, 12, 3), date(2026, 11, 28), date(2026, 11, 20), None]
        z = narudzbe.zbir(d, [45, 60, 120, 99, 50], date(2026, 12, 3))
        self.assertEqual((z["dan"], z["promet_dan"], z["sedmica"], z["promet_sedmica"]), (2, 105, 3, 225))

    def test_bez_kljuca(self):
        os.environ.pop("GOOGLE_SA_JSON", None)
        self.assertEqual(narudzbe.procitaj(date(2026, 12, 3)), {})


if __name__ == "__main__":
    unittest.main()
