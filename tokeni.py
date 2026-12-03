"""Threads tokeni koji se sami obnavljaju.

Pocetni tokeni su u GitHub secrets THREADS_TOKEN_BA i THREADS_TOKEN_RS i ostaju tamo.
Obnovljeni tokeni se cuvaju sifrovani u tokeni.enc (AES-256, openssl). Kljuc se izvodi
iz pocetnih secretsa, pa ga zna samo GitHub i niko ga ne mora nigdje upisivati.

python tokeni.py obnovi   -> obnovi token kojem je ostalo manje od PRAG_DANA (ili nema tokeni.enc)
python tokeni.py provjeri -> ispise profil i koliko dana je ostalo (bez tokena)
Iz koda: tokeni.daj("BA") vraca najsvjeziji token.
"""
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

FAJL = "tokeni.enc"
PROFILI = ("BA", "RS")
PRAG_DANA = 15  # tokeni traju 60 dana; obnova kad ostane manje od 15 (tj. svakih oko 45 dana)
API = "https://graph.threads.net"


def _kljuc():
    sjeme = "gloria|" + "|".join(os.environ.get(f"THREADS_TOKEN_{p}", "").strip() for p in PROFILI)
    if sjeme == "gloria||":
        return None
    return hashlib.sha256(sjeme.encode()).hexdigest()


def _openssl(argumenti, ulaz, kljuc):
    r = subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-a", "-A",
                        *argumenti, "-pass", "env:GLORIA_K"], input=ulaz, capture_output=True,
                       env={**os.environ, "GLORIA_K": kljuc})
    if r.returncode != 0:
        raise RuntimeError("openssl: " + r.stderr.decode()[:200])
    return r.stdout


def ucitaj():
    """Vrati {"BA": {"token":..., "istice":ts}, ...}. Ako nema tokeni.enc ili ne moze da se procita, uzme secrets."""
    kljuc = _kljuc()
    if kljuc and os.path.exists(FAJL):
        try:
            return json.loads(_openssl(["-d"], open(FAJL, "rb").read().strip(), kljuc))
        except Exception as e:
            print(f"tokeni.enc se ne moze procitati ({e}), koristim secrets")
    return {p: {"token": os.environ.get(f"THREADS_TOKEN_{p}", "").strip(), "istice": 0} for p in PROFILI}


def sacuvaj(podaci):
    kljuc = _kljuc()
    if not kljuc:
        raise RuntimeError("nema THREADS_TOKEN secretsa, ne mogu sifrovati")
    open(FAJL, "wb").write(_openssl([], json.dumps(podaci).encode(), kljuc) + b"\n")


def daj(profil):
    t = ucitaj().get(profil, {}).get("token", "")
    return t or os.environ.get(f"THREADS_TOKEN_{profil}", "").strip()


def _get(put, parametri):
    url = f"{API}{put}?{urllib.parse.urlencode(parametri)}"
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{put}: {e.code} {e.read().decode()[:200]}") from None


def obnovi(sve=False):
    podaci = ucitaj()
    sad = time.time()
    greske = 0
    promjena = False
    for p in PROFILI:
        z = podaci.get(p) or {}
        if not z.get("token"):
            print(f"{p}: nema tokena")
            greske += 1
            continue
        ostalo = (z.get("istice", 0) - sad) / 86400
        if not sve and ostalo >= PRAG_DANA:
            print(f"{p}: ostalo {ostalo:.0f} dana, ne treba obnova")
            continue
        try:
            r = _get("/refresh_access_token", {"grant_type": "th_refresh_token", "access_token": z["token"]})
            podaci[p] = {"token": r["access_token"], "istice": int(sad + int(r["expires_in"]))}
            promjena = True
            print(f"{p}: obnovljen, traje {int(r['expires_in']) / 86400:.0f} dana")
        except Exception as e:
            greske += 1
            print(f"{p}: GRESKA pri obnovi: {e}")
    if promjena:
        sacuvaj(podaci)
    return greske


def provjeri():
    podaci = ucitaj()
    greske = 0
    for p in PROFILI:
        z = podaci.get(p) or {}
        try:
            me = _get("/v1.0/me", {"fields": "username", "access_token": z.get("token", "")})
            dani = (z.get("istice", 0) - time.time()) / 86400
            print(f"{p}: @{me.get('username')}, ostalo {'nepoznato' if not z.get('istice') else f'{dani:.0f} dana'}")
        except Exception as e:
            greske += 1
            print(f"{p}: GRESKA {e}")
    return greske


if __name__ == "__main__":
    komanda = sys.argv[1] if len(sys.argv) > 1 else "provjeri"
    if komanda == "obnovi":
        sys.exit(1 if obnovi(sve="--sve" in sys.argv) else 0)
    sys.exit(1 if provjeri() else 0)
