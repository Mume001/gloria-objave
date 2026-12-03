"""Objavljuje Gloria objave iz plan.json kad im dodje vrijeme.

Kanal po objavi: "kanal" = threads (zadano), fb ili ig.
Pokrece ga GitHub Actions. Tokeni su u GitHub secrets:
THREADS_TOKEN_BA, THREADS_TOKEN_RS (Threads, obnovljeni su u tokeni.enc, vidi tokeni.py) i META_TOKEN (FB i IG, dugi korisnicki token).
Objavljeno se pamti u objavljeno.json.
"""
import json
import os
import tokeni
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

API = "https://graph.threads.net/v1.0"
GRAPH = "https://graph.facebook.com/v27.0"
STRANICE = {"BA": "1199521696576115", "RS": "1204671499394140"}
TZ = ZoneInfo("Europe/Sarajevo")
REPO = os.environ.get("GITHUB_REPOSITORY", "Mume001/gloria-objave")
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")
SLIKE_URL = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/slike/"
KASNJENJE = timedelta(hours=12)  # starije od ovoga se ne salje
# Ako GitHub zakasni, po profilu se salje samo najnovija dospjela objava, starije se preskacu,
# da ne izadje vise objava odjednom.


def poziv(metoda, put, parametri, baza=None):
    baza = baza or API
    data = urllib.parse.urlencode(parametri).encode()
    if metoda == "GET":
        req = urllib.request.Request(f"{baza}{put}?{data.decode()}")
    else:
        req = urllib.request.Request(f"{baza}{put}", data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{put}: {e.code} {e.read().decode()[:300]}") from None


def objavi(token, objava):
    ja = poziv("GET", "/me", {"fields": "id,username", "access_token": token})
    p = {"text": objava["tekst"], "access_token": token}
    if objava.get("slika"):
        p["media_type"] = "IMAGE"
        p["image_url"] = SLIKE_URL + urllib.parse.quote(objava["slika"])
    else:
        p["media_type"] = "TEXT"
    kontejner = poziv("POST", f"/{ja['id']}/threads", p)["id"]
    for _ in range(12):  # Meta trazi da kontejner bude spreman
        s = poziv("GET", f"/{kontejner}", {"fields": "status,error_message", "access_token": token})
        if s.get("status") == "FINISHED":
            break
        if s.get("status") == "ERROR":
            raise RuntimeError(f"kontejner: {s.get('error_message')}")
        time.sleep(10)
    r = poziv("POST", f"/{ja['id']}/threads_publish", {"creation_id": kontejner, "access_token": token})
    return ja["username"], r["id"]


_stranice = {}


def stranica(token, profil):
    """Vraca (page_token, ig_id) za profil, preko /me/accounts. Page token iz dugog tokena ne istice."""
    if not _stranice:
        r = poziv("GET", "/me/accounts", {"fields": "id,access_token,instagram_business_account",
                                           "limit": "100", "access_token": token}, GRAPH)
        for s in r.get("data", []):
            _stranice[s["id"]] = (s["access_token"], (s.get("instagram_business_account") or {}).get("id"))
    sid = STRANICE[profil]
    if sid not in _stranice:
        raise RuntimeError(f"token nema pristup stranici {sid}")
    return sid, *_stranice[sid]


def objavi_meta(token, objava, kanal):
    sid, ptoken, ig = stranica(token, objava["profil"])
    slika = SLIKE_URL + urllib.parse.quote(objava["slika"])
    if kanal == "fb":
        r = poziv("POST", f"/{sid}/photos", {"url": slika, "caption": objava["tekst"],
                                             "access_token": ptoken}, GRAPH)
        return f"fb:{sid}", r.get("post_id") or r["id"]
    if not ig:
        raise RuntimeError("stranica nema povezan IG nalog")
    kontejner = poziv("POST", f"/{ig}/media", {"image_url": slika, "caption": objava["tekst"],
                                                "access_token": ptoken}, GRAPH)["id"]
    for _ in range(12):
        s = poziv("GET", f"/{kontejner}", {"fields": "status_code", "access_token": ptoken}, GRAPH)
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") == "ERROR":
            raise RuntimeError("IG kontejner ERROR")
        time.sleep(10)
    r = poziv("POST", f"/{ig}/media_publish", {"creation_id": kontejner, "access_token": ptoken}, GRAPH)
    return f"ig:{ig}", r["id"]


def main():
    plan = json.load(open("plan.json", encoding="utf-8"))
    try:
        gotovo = json.load(open("objavljeno.json", encoding="utf-8"))
    except FileNotFoundError:
        gotovo = {}
    sad = datetime.now(TZ)
    greske = 0
    dospjelo = {}
    for o in plan:
        if o["id"] in gotovo:
            continue
        kada = datetime.fromisoformat(o["kada"]).replace(tzinfo=TZ)
        if kada > sad:
            continue
        dospjelo.setdefault((o["profil"], o.get("kanal", "threads")), []).append((kada, o))
    for (profil, kanal), lista in dospjelo.items():
        lista.sort(key=lambda x: x[0])
        *stare, (kada, o) = lista
        for _, s_ in stare:
            gotovo[s_["id"]] = {"status": "propusteno", "vrijeme": sad.isoformat(timespec="minutes")}
            print(f"PROPUSTENO {s_['id']} (stigla novija)")
        if sad - kada > KASNJENJE:
            gotovo[o["id"]] = {"status": "propusteno", "vrijeme": sad.isoformat(timespec="minutes")}
            print(f"PROPUSTENO {o['id']} (prestaro)")
            continue
        ime = "META_TOKEN" if kanal in ("fb", "ig") else f"THREADS_TOKEN_{profil}"
        token = os.environ.get(ime, "").strip() if kanal in ("fb", "ig") else tokeni.daj(profil)
        if not token:
            print(f"NEMA {ime}, preskacem {o['id']}")
            continue
        try:
            if kanal in ("fb", "ig"):
                korisnik, post_id = objavi_meta(token, o, kanal)
            else:
                korisnik, post_id = objavi(token, o)
            gotovo[o["id"]] = {"status": "objavljeno", "profil": korisnik, "post": post_id,
                               "vrijeme": datetime.now(TZ).isoformat(timespec="minutes")}
            print(f"OK {o['id']} -> @{korisnik} {post_id}")
        except Exception as e:
            greske += 1
            print(f"GRESKA {o['id']}: {e}")
    json.dump(gotovo, open("objavljeno.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    sys.exit(1 if greske else 0)


if __name__ == "__main__":
    main()
