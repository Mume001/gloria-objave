"""Test M4 bez mreze: Meta API je lazan, nista se ne salje. python -m unittest discover -s testovi"""
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import m4  # noqa: E402

SADA = datetime(2026, 12, 4, 9, 0, tzinfo=m4.TZ)


def lazni_sve(put, p, token):
    if put.endswith("/insights"):
        return {"data": [{"campaign_name": "K1", "adset_name": "Zene 25-45", "adset_id": "1", "spend": "10.00",
                          "impressions": "4000", "reach": "1000", "frequency": "4.0", "cpm": "2.5", "ctr": "1.2",
                          "cpc": "0.2", "actions": [{"action_type": m4.RAZGOVOR, "value": "4"}]}]}
    if put.endswith("/adsets"):
        return {"data": [{"id": "1", "name": "Zene 25-45", "campaign": {"stop_time": "2026-12-05T23:00:00+0100"}},
                         {"id": "2", "name": "Muskarci", "campaign": {}}]}
    if put.endswith("/ads"):
        return {"data": [{"name": "Reklama X", "effective_status": "DISAPPROVED", "adset": {"name": "Muskarci"}}]}
    return {"data": []}


def lazni_get(put, p, token):
    if put == "/debug_token":
        return {"data": {"expires_at": 0}}
    return {"name": "r", "account_status": 1, "currency": "USD", "amount_spent": "12345"}


class M4Test(unittest.TestCase):
    def test_poruka_i_oznake(self):
        with mock.patch.object(m4, "sve", lazni_sve), mock.patch.object(m4, "get", lazni_get):
            tekst, podaci = m4.napravi("x", "yesterday", SADA)
        self.assertTrue(tekst.startswith("TEST:"))
        self.assertIn("BiH: 10,00 USD, 4 poruke, 2,50 USD po poruci", tekst)
        self.assertIn("Najjeftinije: Zene 25-45 2,50", tekst)
        self.assertIn("Odbijene reklame: Muskarci", tekst)
        self.assertNotIn("CPM", tekst)
        self.assertLess(len(tekst.splitlines()), 20)
        o = " ".join(podaci["oznake"])
        self.assertIn("frekvencija 4,00", o)
        self.assertIn("Muskarci: aktivan, potrosnja 0", o)
        self.assertIn("kampanja zavrsava 2026-12-05", o)
        self.assertIn("DISAPPROVED", o)
        self.assertNotRegex(tekst, "[\u2013\u2014]")

    def test_bez_test_zastavice_ne_radi(self):
        self.assertEqual(m4.main([]), 2)

    def test_greska_api_ne_rusi(self):
        with mock.patch.object(m4, "sve", lambda *a: {"greska": "/x HTTP 400 nema dozvole"}), \
             mock.patch.object(m4, "get", lambda *a: {"greska": "/y HTTP 400"}):
            tekst, podaci = m4.napravi("x", "today", SADA)
        self.assertIn("nije pročitan", tekst)


if __name__ == "__main__":
    unittest.main()


class M4PraviTest(unittest.TestCase):
    """4.12.2026: pravi rad. Javni izlaz (m4/oznake.json) nikad nema nista iz Sheeta."""

    def test_javni_izlaz_bez_sheeta(self):
        with mock.patch.object(m4, "sve", lazni_sve), mock.patch.object(m4, "get", lazni_get), \
             mock.patch.object(m4.narudzbe, "procitaj", lambda d: {"BiH": {"dan": 3, "promet_dan": 360.0, "sedmica": 9,
                                                                          "promet_sedmica": 1080.0, "valuta": "KM"},
                                                                  "RS": {"greska": "Sheets HTTP 403"}}):
            tekst, podaci = m4.napravi("x", "yesterday", SADA)
        j = m4.javni_izlaz(podaci)
        s = str(j)
        self.assertNotIn("promet", s)
        self.assertNotIn("Sheet", s)
        self.assertNotIn("narudzbe", s)
        self.assertTrue(any("DISAPPROVED" in o for o in j["akcija"]))
        self.assertIn("ad_setovi", j["racuni"]["BiH"])

    def test_novac(self):
        self.assertEqual(m4.novac({"spend_cap": "50000", "amount_spent": "45000"}, 30), {"ostalo_usd": 50.0, "dana": 1.7})
        self.assertIsNone(m4.novac({"amount_spent": "45000"}, 30))
