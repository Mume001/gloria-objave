"""M5 Gloria (4.12.2026): FB i IG objave preko Graph API (objavi.py) umjesto rucnog zakazivanja u Business Suiteu.

Nista ne objavljuje. Dvije stvari:

1) Pretvori plan sedmice (isti oblik kao Threads plan: id, profil, kada, slika, tekst) u FB i IG stavke:
   python meta_plan.py napravi <plan-sedmice.json> [--od 2026-12-12] [--izlaz meta-plan.json]
   Za svaku objavu SA slikom nastaju dvije stavke: "<id>_fb" (kanal fb) i "<id>_ig" (kanal ig).
   Objave bez slike (savjeti u 12:00) ostaju samo za Threads. Rezultat se NE dodaje u plan.json sam:
   dodaje se rucno tek kad Mume ugasi zakazivanje u Business Suiteu za te dane (nikad dva puta ista objava).

2) Suha proba: sta bi objavi.py uradio, bez ijednog POST poziva:
   python meta_plan.py suho [meta-plan.json] [--do 2026-12-19]
   Provjeri: slika postoji u slike/, IG tekst do 2200 znakova i do 30 hashtagova, id nije vec u plan.json
   ni objavljeno.json, i (ako postoji META_TOKEN) da token vidi obje stranice i IG nalog (samo GET /me/accounts).
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import objavi

IG_MAX = 2200


def napravi(plan_sedmice, od):
    out = []
    for o in plan_sedmice:
        if not o.get("slika") or o.get("kanal", "threads") != "threads":
            continue
        if o["kada"][:10] < od:
            continue
        for kanal in ("fb", "ig"):
            out.append({"id": f"{o['id']}_{kanal}", "profil": o["profil"], "kada": o["kada"], "kanal": kanal,
                        "slika": o["slika"], "tekst": o["tekst"]})
    return out


def provjeri(stavke, plan, gotovo, slike_dir, do=None, citaj_stranice=None):
    """Vrati (redovi izvjestaja, broj problema). citaj_stranice() -> {page_id: ig_id} ili None (bez tokena)."""
    ids_plan = {o["id"] for o in plan}
    redovi, problemi = [], 0
    stranice = citaj_stranice() if citaj_stranice else None
    for o in sorted(stavke, key=lambda x: (x["kada"], x["profil"], x["kanal"])):
        if do and o["kada"][:10] > do:
            continue
        p = []
        if not (slike_dir / o["slika"]).exists():
            p.append(f"nema slike slike/{o['slika']}")
        if o["kanal"] == "ig":
            if len(o["tekst"]) > IG_MAX:
                p.append(f"IG tekst {len(o['tekst'])} znakova (max {IG_MAX})")
            if o["tekst"].count("#") > 30:
                p.append("IG vise od 30 hashtagova")
        if o["id"] in ids_plan:
            p.append("id vec postoji u plan.json")
        if o["id"] in gotovo:
            p.append("vec objavljeno")
        if o["profil"] not in objavi.STRANICE:
            p.append(f"nepoznat profil {o['profil']}")
        elif stranice is not None:
            sid = objavi.STRANICE[o["profil"]]
            if sid not in stranice:
                p.append(f"token ne vidi stranicu {sid}")
            elif o["kanal"] == "ig" and not stranice[sid]:
                p.append("stranica nema povezan IG nalog")
        problemi += bool(p)
        redovi.append(f"{o['kada']} {o['profil']} {o['kanal']:2} {o['id']}: " + ("; ".join(p) if p else "ok, objavio bi"))
    return redovi, problemi


def stranice_iz_tokena(token):
    def citaj():
        r = objavi.poziv("GET", "/me/accounts", {"fields": "id,instagram_business_account", "limit": "100",
                                                 "access_token": token}, objavi.GRAPH)
        return {s["id"]: (s.get("instagram_business_account") or {}).get("id") for s in r.get("data", [])}
    return citaj


def _arg(argv, ime, zadano=None):
    return argv[argv.index(ime) + 1] if ime in argv else zadano


def main(argv):
    if not argv or argv[0] not in ("napravi", "suho"):
        print(__doc__)
        return 2
    if argv[0] == "napravi":
        plan_sedmice = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        stavke = napravi(plan_sedmice, _arg(argv, "--od", "2026-12-12"))
        izlaz = Path(_arg(argv, "--izlaz", "meta-plan.json"))
        izlaz.write_text(json.dumps(stavke, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{len(stavke)} FB i IG stavki -> {izlaz} (plan.json nije diran)")
        return 0
    fajl = Path(argv[1]) if len(argv) > 1 and not argv[1].startswith("--") else Path("meta-plan.json")
    stavke = json.loads(fajl.read_text(encoding="utf-8"))
    plan = json.loads(Path("plan.json").read_text(encoding="utf-8"))
    gotovo = json.loads(Path("objavljeno.json").read_text(encoding="utf-8")) if Path("objavljeno.json").exists() else {}
    token = os.environ.get("META_TOKEN", "").strip()
    citaj = stranice_iz_tokena(token) if token else None
    try:
        redovi, problemi = provjeri(stavke, plan, gotovo, Path("slike"), _arg(argv, "--do"), citaj)
    except RuntimeError as e:
        print(f"TEST: token ne radi ({str(e)[:160]}); provjera bez stranica:")
        redovi, problemi = provjeri(stavke, plan, gotovo, Path("slike"), _arg(argv, "--do"), None)
        problemi += 1
    print(f"TEST: suha proba M5 {datetime.now(objavi.TZ):%d.%m. %H:%M}, {len(redovi)} stavki, {problemi} sa problemom"
          + ("" if token else " (bez META_TOKEN: stranice nisu provjerene)"))
    print("\n".join(redovi))
    return 1 if problemi else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
