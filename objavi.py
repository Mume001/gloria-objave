"""Objavljuje Gloria Threads objave iz plan.json kad im dodje vrijeme.

Pokrece ga GitHub Actions. Tokeni su u GitHub secrets:
THREADS_TOKEN_BA i THREADS_TOKEN_RS. Objavljeno se pamti u objavljeno.json.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

API = "https://graph.threads.net/v1.0"
TZ = ZoneInfo("Europe/Sarajevo")
REPO = os.environ.get("GITHUB_REPOSITORY", "Mume001/gloria-objave")
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")
SLIKE_URL = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/slike/"
KASNJENJE = timedelta(hours=12)  # starije od ovoga se ne salje
# Ako GitHub zakasni, po profilu se salje samo najnovija dospjela objava, starije se preskacu,
# da ne izadje vise objava odjednom.


def poziv(metoda, put, parametri):
    data = urllib.parse.urlencode(parametri).encode()
    if metoda == "GET":
        req = urllib.request.Request(f"{API}{put}?{data.decode()}")
    else:
        req = urllib.request.Request(f"{API}{put}", data=data, method="POST")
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
        dospjelo.setdefault(o["profil"], []).append((kada, o))
    for profil, lista in dospjelo.items():
        lista.sort(key=lambda x: x[0])
        *stare, (kada, o) = lista
        for _, s_ in stare:
            gotovo[s_["id"]] = {"status": "propusteno", "vrijeme": sad.isoformat(timespec="minutes")}
            print(f"PROPUSTENO {s_['id']} (stigla novija)")
        if sad - kada > KASNJENJE:
            gotovo[o["id"]] = {"status": "propusteno", "vrijeme": sad.isoformat(timespec="minutes")}
            print(f"PROPUSTENO {o['id']} (prestaro)")
            continue
        token = os.environ.get(f"THREADS_TOKEN_{profil}", "").strip()
        if not token:
            print(f"NEMA TOKENA za {profil}, preskacem {o['id']}")
            continue
        try:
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
