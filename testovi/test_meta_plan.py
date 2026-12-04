"""Test M5 (meta_plan.py) bez mreze i bez objavljivanja."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import meta_plan  # noqa: E402

SEDMICA = [
    {"id": "sub12_10_BA", "profil": "BA", "kada": "2026-12-12T10:00", "slika": "a.jpg", "tekst": "Tekst"},
    {"id": "2026-12-12_12_BA", "profil": "BA", "kada": "2026-12-12T12:00", "slika": None, "tekst": "Savjet"},
    {"id": "pet11_10_BA", "profil": "BA", "kada": "2026-12-11T10:00", "slika": "b.jpg", "tekst": "Staro"},
]


class MetaPlanTest(unittest.TestCase):
    def test_napravi(self):
        s = meta_plan.napravi(SEDMICA, "2026-12-12")
        self.assertEqual([x["id"] for x in s], ["sub12_10_BA_fb", "sub12_10_BA_ig"])
        self.assertEqual({x["kanal"] for x in s}, {"fb", "ig"})

    def test_suho_provjere(self):
        s = meta_plan.napravi(SEDMICA, "2026-12-12")
        s[1]["tekst"] = "x" * 2300
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.jpg").write_bytes(b"1")
            redovi, n = meta_plan.provjeri(s, [{"id": "sub12_10_BA_fb"}], {}, Path(d))
            self.assertEqual(n, 2)
            self.assertIn("id vec postoji", redovi[0])
            self.assertIn("2300 znakova", redovi[1])
            redovi, n = meta_plan.provjeri(meta_plan.napravi(SEDMICA, "2026-12-12"), [], {}, Path(d),
                                           citaj_stranice=lambda: {meta_plan.objavi.STRANICE["BA"]: None})
            self.assertEqual(n, 1)
            self.assertIn("nema povezan IG", redovi[1])

    def test_nema_post_poziva(self):
        with mock.patch.object(meta_plan.objavi, "poziv", side_effect=AssertionError("mreza")) as p:
            meta_plan.napravi(SEDMICA, "2026-12-01")
            p.assert_not_called()


if __name__ == "__main__":
    unittest.main()
