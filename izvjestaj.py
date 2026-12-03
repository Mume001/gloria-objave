"""Dnevni izvjestaj Gloria reklama, bez Claudea.

Cita potrosnju i razgovore po grupi reklama (jucer i danas) za BiH i RS racun
i pise izvjestaji/zadnji.md i izvjestaji/<datum>.md. Token: secret META_TOKEN (ads_read).
Zakazana provjera reklama (Claude, Sonnet) cita samo izvjestaji/zadnji.md.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

GRAPH = "https://graph.facebook.com/v27.0"
RACUNI = {"BiH": "29846225768329291", "RS": "1206117701900699"}
RAZGOVOR = "onsite_conversion.messaging_conversation_started_7d"
TZ = ZoneInfo("Europe/Sarajevo")


def get(put, p):
    url = f"{GRAPH}{put}?{urllib.parse.urlencode(p)}"
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{put}: {e.code} {e.read().decode()[:300]}") from None


def redovi(token, racun, period):
    r = get(f"/act_{racun}/insights", {
        "level": "adset", "date_preset": period, "limit": "100", "access_token": token,
        "fields": "campaign_name,adset_name,adset_id,spend,actions",
    })
    out = []
    for x in r.get("data", []):
        raz = sum(int(float(a["value"])) for a in x.get("actions", []) if a["action_type"] == RAZGOVOR)
        out.append((x["campaign_name"], x["adset_name"], float(x["spend"]), raz))
    return out


def main():
    token = os.environ.get("META_TOKEN", "").strip()
    if not token:
        print("NEMA META_TOKEN, izvjestaj se ne pravi")
        return 0
    sad = datetime.now(TZ)
    t = [f"# Izvjestaj reklama {sad:%d.%m.%Y %H:%M} (Sarajevo)", ""]
    for zemlja, racun in RACUNI.items():
        for period, naslov in (("yesterday", "jucer"), ("today", "danas do sada")):
            rows = redovi(token, racun, period)
            uk = sum(r[2] for r in rows)
            ukr = sum(r[3] for r in rows)
            cpr = f"{uk / ukr:.2f}" if ukr else "nema"
            t.append(f"## {zemlja} {naslov}: {uk:.2f} USD, {ukr} razgovora, {cpr} USD po razgovoru")
            for kamp, grupa, potr, raz in sorted(rows, key=lambda r: -r[2]):
                c = f"{potr / raz:.2f}" if raz else "nema"
                t.append(f"- {grupa} ({kamp}): {potr:.2f} USD, {raz} razgovora, {c}")
            t.append("")
    d = Path("izvjestaji")
    d.mkdir(exist_ok=True)
    tekst = "\n".join(t) + "\n"
    (d / "zadnji.md").write_text(tekst, encoding="utf-8")
    (d / f"{sad:%Y-%m-%d_%H%M}.md").write_text(tekst, encoding="utf-8")
    print(tekst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
