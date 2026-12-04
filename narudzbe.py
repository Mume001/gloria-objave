"""Narudzbe iz Google Sheetova (samo citanje, preko servisnog naloga gloria-narudzbe@gloria-m4).

Cita samo kolonu A (datum) i H (cijena). Imena, telefoni i adrese se ne citaju i nikad ne idu u repo ni u log.
Secret: GOOGLE_SA_JSON (cijeli JSON kljuc servisnog naloga). Sheetovi su podijeljeni sa nalogom kao Viewer.
"""
import json
import os
import re
from datetime import date, timedelta

SHEETOVI = {
    "BiH": ("10kYrYksx0de76JU9Av3_2pi-IkI1KV5eHMpFj_n4clI", "KM"),
    "RS": ("14dOYh_lo1KBKUswy1gOAy0TGZ1W1DBZNiMJUlIZRx5g", "RSD"),
}
LIST = "List 1"
DATUM = re.compile(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})")
BROJ = re.compile(r"\d+(?:[.,]\d+)?")


def datum(tekst):
    m = DATUM.search(str(tekst or ""))
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def cijena(tekst):
    m = BROJ.search(str(tekst or ""))
    return float(m.group(0).replace(",", ".")) if m else 0.0


def zbir(datumi, cijene, dan):
    """Broj narudzbi i promet za dan i za zadnjih 7 dana zakljucno sa tim danom."""
    od7 = dan - timedelta(days=6)
    n = n7 = 0
    p = p7 = 0.0
    for d, c in zip(datumi, cijene):
        if d is None:
            continue
        if d == dan:
            n += 1
            p += c
        if od7 <= d <= dan:
            n7 += 1
            p7 += c
    return {"dan": n, "promet_dan": p, "sedmica": n7, "promet_sedmica": p7}


def _servis():
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession
    info = json.loads(os.environ["GOOGLE_SA_JSON"])
    kred = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"])
    return AuthorizedSession(kred)


def procitaj(dan):
    """Vrati {zemlja: zbir ili {'greska': ...}}. Bez GOOGLE_SA_JSON vraca prazno."""
    if not os.environ.get("GOOGLE_SA_JSON", "").strip():
        return {}
    try:
        s = _servis()
    except Exception as e:  # los kljuc ili nema biblioteke
        return {z: {"greska": f"servisni nalog: {type(e).__name__}"} for z in SHEETOVI}
    out = {}
    for zemlja, (sid, valuta) in SHEETOVI.items():
        try:
            r = s.get(f"https://sheets.googleapis.com/v4/spreadsheets/{sid}/values:batchGet",
                      params=[("ranges", f"'{LIST}'!A2:A"), ("ranges", f"'{LIST}'!H2:H")], timeout=30)
            if r.status_code != 200:
                out[zemlja] = {"greska": f"Sheets HTTP {r.status_code}"}
                continue
            vr = r.json().get("valueRanges", [])
            kol_a = [(x[0] if x else "") for x in vr[0].get("values", [])] if vr else []
            kol_h = [(x[0] if x else "") for x in vr[1].get("values", [])] if len(vr) > 1 else []
            kol_h += [""] * (len(kol_a) - len(kol_h))
            z = zbir([datum(x) for x in kol_a], [cijena(x) for x in kol_h], dan)
            z["valuta"] = valuta
            out[zemlja] = z
        except Exception as e:
            out[zemlja] = {"greska": f"Sheets: {type(e).__name__}"}
    return out
