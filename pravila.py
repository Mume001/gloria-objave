"""Postavlja Meta automatska pravila za gasenje losih grupa reklama (zastita izmedju provjera).

Pokrece se jednom, rucno (workflow "Postavi Meta pravila"). Token: secret META_TOKEN (ads_management).
Pravila (samo ABO test kampanje, provjera svakih 30 min):
1. Grupa potrosila vise od 6 USD od starta, a nema nijedan razgovor -> pauza.
2. Grupa u zadnja 3 dana potrosila vise od 10 USD, a razgovor kosta vise od 4 USD -> pauza.
Iznosi su u centima. Na prvom pokretanju skripta ispise sta je Meta sacuvala, to treba provjeriti.
"""
import json
import os
import sys
import urllib.parse
import urllib.request

GRAPH = "https://graph.facebook.com/v27.0"
KAMPANJE = {
    "29846225768329291": "120251447809540035",  # BiH - ABO Test - Dnevni
    "1206117701900699": "120253109501410374",   # RS - ABO Test - Dnevni
}


def poziv(metoda, put, p):
    data = urllib.parse.urlencode(p).encode()
    req = urllib.request.Request(f"{GRAPH}{put}" + ("" if metoda == "POST" else "?" + data.decode()),
                                 data=data if metoda == "POST" else None, method=metoda)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{put}: {e.code} {e.read().decode()[:400]}") from None


def pravilo(ime, kampanja, period, filteri):
    return {
        "name": ime,
        "evaluation_spec": json.dumps({
            "evaluation_type": "SCHEDULE",
            "filters": [
                {"field": "entity_type", "value": "ADSET", "operator": "EQUAL"},
                {"field": "campaign.id", "value": [kampanja], "operator": "IN"},
                {"field": "time_preset", "value": period, "operator": "EQUAL"},
            ] + filteri,
        }),
        "execution_spec": json.dumps({"execution_type": "PAUSE"}),
        "schedule_spec": json.dumps({"schedule_type": "SEMI_HOURLY"}),
        "status": "ENABLED",
    }


def main():
    token = os.environ.get("META_TOKEN", "").strip()
    if not token:
        print("NEMA META_TOKEN")
        return 1
    for racun, kamp in KAMPANJE.items():
        postojeca = {r["name"] for r in poziv("GET", f"/act_{racun}/adrules_library",
                                              {"fields": "name", "access_token": token}).get("data", [])}
        za = [
            pravilo("Gloria: 6 USD bez razgovora", kamp, "LIFETIME", [
                {"field": "spent", "value": 600, "operator": "GREATER_THAN"},
                {"field": "results", "value": 1, "operator": "LESS_THAN"},
            ]),
            pravilo("Gloria: skup razgovor 3 dana", kamp, "LAST_3_DAYS", [
                {"field": "spent", "value": 1000, "operator": "GREATER_THAN"},
                {"field": "cost_per_result", "value": 400, "operator": "GREATER_THAN"},
            ]),
        ]
        for p in za:
            if p["name"] in postojeca:
                print(f"{racun}: vec postoji '{p['name']}'")
                continue
            r = poziv("POST", f"/act_{racun}/adrules_library", dict(p, access_token=token))
            sacuvano = poziv("GET", f"/{r['id']}", {"fields": "name,evaluation_spec,status", "access_token": token})
            print(f"{racun}: napravljeno {json.dumps(sacuvano, ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
