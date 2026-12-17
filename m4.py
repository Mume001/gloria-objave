"""M4 reklame Gloria (TEST nacin, 4.12.2026). Samo CITA Meta API (GET); nista ne gasi, ne mijenja i ne trosi.

Po ad setu: potrosnja, CPM, CTR, CPC, frekvencija, razgovori, cijena po razgovoru.
Oznake: odbijene reklame, aktivni ad set sa potrosnjom 0, kraj lifetime kampanje ili ad seta za 2 dana ili manje,
frekvencija iznad 3. Stanje racuna i rok tokena ako ih API daje.
Narudzbe iz Sheeta: preko servisnog naloga (narudzbe.py, secret GOOGLE_SA_JSON), samo datum i cijena; cijena po
narudzbi = potrosnja / broj narudzbi tog dana. Iz Sheeta se nikad nista ne upisuje u ovaj javni repo ni u log.

python m4.py --test [--jutro|--vece] [--suho]
  --jutro: jucer cijeli dan (podrazumijevano prije 14:00), --vece: danas do sada.
  --suho: ispis bez slanja na Telegram.
Secrets: META_TOKEN (citanje), TELEGRAM_TOKEN i TELEGRAM_CHAT_ID (bot dezurni). Tajne se nikad ne ispisuju.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime

from datetime import timedelta

import narudzbe
from izvjestaj import GRAPH, RACUNI, RAZGOVOR, TZ

POLJA_INSIGHTS = "campaign_name,campaign_id,adset_name,adset_id,spend,impressions,reach,frequency,cpm,ctr,cpc,actions"
FREKV_PRAG = 3.0
KRAJ_DANA = 2


def get(put, p, token):
    """Samo GET. Greska vraca {'greska': ...} da izvjestaj ide dalje bez tog dijela."""
    q = dict(p, access_token=token)
    url = f"{GRAPH}{put}?{urllib.parse.urlencode(q)}"
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            poruka = json.loads(e.read().decode()).get("error", {}).get("message", "")[:160]
        except Exception:
            poruka = ""
        return {"greska": f"{put} HTTP {e.code} {poruka}"}
    except Exception as e:
        return {"greska": f"{put} {type(e).__name__}"}


def sve(put, p, token):
    """Sve stranice rezultata (paging.next), najvise 10 stranica."""
    r = get(put, p, token)
    if "greska" in r:
        return r
    data = list(r.get("data", []))
    n = 0
    while r.get("paging", {}).get("next") and n < 10:
        try:
            with urllib.request.urlopen(r["paging"]["next"], timeout=60) as o:
                r = json.load(o)
        except Exception as e:
            return {"data": data, "greska": f"{put} stranica {n + 2}: {type(e).__name__}"}
        data += r.get("data", [])
        n += 1
    return {"data": data}


def broj(x, k):
    try:
        return float(x.get(k) or 0)
    except (TypeError, ValueError):
        return 0.0


def razgovori(x):
    return sum(int(float(a.get("value", 0))) for a in x.get("actions", []) or [] if a.get("action_type") == RAZGOVOR)


def ad_setovi_insights(token, racun, period):
    r = sve(f"/act_{racun}/insights", {"level": "adset", "date_preset": period, "limit": "100",
                                        "fields": POLJA_INSIGHTS}, token)
    redovi = []
    for x in r.get("data", []):
        raz = razgovori(x)
        sp = broj(x, "spend")
        redovi.append({"kampanja": x.get("campaign_name", ""), "ad_set": x.get("adset_name", ""),
                       "adset_id": x.get("adset_id"), "potrosnja": sp, "prikazi": int(broj(x, "impressions")),
                       "doseg": int(broj(x, "reach")), "frekvencija": broj(x, "frequency"), "cpm": broj(x, "cpm"),
                       "ctr": broj(x, "ctr"), "cpc": broj(x, "cpc"), "razgovori": raz,
                       "po_razgovoru": (sp / raz) if raz else None})
    return redovi, r.get("greska")


def aktivni_ad_setovi(token, racun):
    r = sve(f"/act_{racun}/adsets", {"fields": "id,name,effective_status,end_time,lifetime_budget,daily_budget,"
                                               "campaign{name,stop_time,lifetime_budget,effective_status}",
                                     "effective_status": json.dumps(["ACTIVE"]), "limit": "100"}, token)
    return r.get("data", []), r.get("greska")


def odbijene_reklame(token, racun):
    r = sve(f"/act_{racun}/ads", {"fields": "id,name,effective_status,adset{name}",
                                  "effective_status": json.dumps(["DISAPPROVED", "WITH_ISSUES"]), "limit": "100"}, token)
    return r.get("data", []), r.get("greska")


def stanje_racuna(token, racun):
    r = get(f"/act_{racun}", {"fields": "name,account_status,disable_reason,currency,balance,amount_spent,spend_cap,"
                                        "is_prepay_account"}, token)
    if "greska" in r:
        r = get(f"/act_{racun}", {"fields": "name,account_status,currency,amount_spent,spend_cap"}, token)
    return r


def rok_tokena(token):
    r = get("/debug_token", {"input_token": token}, token)
    d = r.get("data", {}) if "greska" not in r else {}
    exp = d.get("expires_at")
    if exp == 0:
        return "token ne istice"
    if exp:
        return f"token istice {datetime.fromtimestamp(exp, TZ):%d.%m.%Y}"
    return "rok tokena nepoznat" + (f" ({r['greska']})" if "greska" in r else "")


def kraj_za(vrijeme, sada):
    if not vrijeme:
        return None
    try:
        t = datetime.strptime(vrijeme, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        return None
    return (t - sada).total_seconds() / 86400


STATUS_RACUNA = {1: "aktivan", 2: "ugasen", 3: "neplaceno", 7: "na provjeri", 8: "ceka placanje", 9: "u grace periodu",
                 100: "zatvaranje", 101: "zatvoren"}


def km(x):
    return f"{x:.2f}".replace(".", ",")


def poruka_rijec(n):
    """1 poruka, 2 poruke, 5 poruka, 22 poruke."""
    return "poruke" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "poruka"


def kratko(ime):
    """Ime ad seta bez prefiksa zemlje i 'Dec'."""
    for p in ("BiH - ", "RS - ", "Dec - "):
        if ime.startswith(p):
            ime = ime[len(p):]
    return ime[:26]


KM_EUR = 1.95583   # fiksni kurs KM
RSD_EUR = 117.2    # NBS kurs se drži oko 117,2 (procjena)


def kurs_usd_eur():
    """USD u EUR (ECB preko frankfurter.app). Greška -> 0.95 (procjena)."""
    try:
        with urllib.request.urlopen("https://api.frankfurter.app/latest?from=USD&to=EUR", timeout=15) as r:
            return float(json.load(r)["rates"]["EUR"])
    except Exception:
        return 0.95


def _h(x):
    return str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def km1(x):
    return f"{x:.1f}".replace(".", ",")


def _cijelo(x):
    return f"{x:,.0f}".replace(",", ".")


def poruka(podaci, narudzbe_sve, sada, nivo="TEST"):
    """17.12.2026 (Mume): tabela + 4 do 5 kratkih redova. Samo potrošnja, poruke, narudžbe, promet i šta je dobro ili loše."""
    naslov = "jučer" if podaci["period"] == "yesterday" else "danas do sada"
    dan = sada - timedelta(days=1) if podaci["period"] == "yesterday" else sada
    usd_eur = podaci.get("usd_eur", 0.95)
    redovi, promet, po_nar, sve_ins, odb_br = [], [], [], [], []
    uk_t = uk_r = uk_n = 0
    eur_promet = 0.0
    citano = True
    for zemlja, r in podaci["racuni"].items():
        ins = [dict(x, zemlja=zemlja) for x in r.get("insights", []) if x["potrosnja"] > 0]
        sve_ins += ins
        t = sum(x["potrosnja"] for x in ins)
        rz = sum(x["razgovori"] for x in ins)
        nz = narudzbe_sve.get(zemlja) or {}
        n = nz.get("dan") if "greska" not in nz else None
        if n is None:
            citano = False
        uk_t += t; uk_r += rz; uk_n += n or 0
        cp = km(t / rz) if rz else "-"
        redovi.append(f"{zemlja:<6}{km1(t) + '$':>8}{rz:>5}{cp:>7}{(n if n is not None else '?'):>5}")
        if n:
            p = nz["promet_dan"]
            promet.append(f"{zemlja} {_cijelo(p)} {nz['valuta']}")
            eur_promet += p / (KM_EUR if nz["valuta"] == "KM" else RSD_EUR)
            po_nar.append(f"{zemlja} {t / n:.0f} $")
        aktivni = {a.get("name") for a in r.get("aktivni", [])}
        odb = [o for o in r.get("odbijene", []) if o.get("effective_status") == "DISAPPROVED"
               and (o.get("adset") or {}).get("name") in aktivni]
        if odb:
            odb_br.append(f"{zemlja} {len(odb)}")
    cp = km(uk_t / uk_r) if uk_r else "-"
    t = [f"📊 <b>Gloria reklame {dan.day}.{dan.month}.</b> ({naslov})", "<pre>",
         f"{'':<6}{'Troš.':>8}{'Por.':>5}{'$/por':>7}{'Nar.':>5}", *redovi,
         f"{'Ukupno':<6}{km1(uk_t) + '$':>8}{uk_r:>5}{cp:>7}{uk_n:>5}", "</pre>"]
    if promet:
        t.append(f"💰 Promet: {' · '.join(promet)} = <b>{_cijelo(eur_promet)} €</b>")
    t.append(f"💸 Reklame: {_cijelo(uk_t * usd_eur)} €" + (f" · po narudžbi {' · '.join(po_nar)}" if po_nar else ""))
    dobri = sorted([x for x in sve_ins if x["razgovori"]], key=lambda x: x["po_razgovoru"])
    if dobri:
        b = dobri[0]
        t.append(f"✅ Najbolje: {_h(kratko(b['ad_set']))} ({b['zemlja']}) {km(b['po_razgovoru'])} $/por")
    losi = [x for x in sve_ins if not x["razgovori"] and x["potrosnja"] >= 4] + \
           [x for x in dobri[1:] if x["po_razgovoru"] >= 4]
    if losi:
        l = max(losi, key=lambda x: (x["po_razgovoru"] or 99, x["potrosnja"]))
        t.append(f"❌ Najslabije: {_h(kratko(l['ad_set']))} ({l['zemlja']}) "
                 + (f"{km(l['po_razgovoru'])} $/por" if l["razgovori"] else f"{km(l['potrosnja'])} $ bez poruke"))
    if odb_br:
        t.append(f"⚠️ Odbijene u aktivnim: {', '.join(odb_br)}")
    for zemlja, r in podaci["racuni"].items():
        nov = r.get("novac")
        if nov and nov["dana"] is not None and nov["dana"] < 2:
            t.append(f"⚠️ {zemlja} novac: ostalo {km(nov['ostalo_usd'])} $")
        if "greska" in r.get("racun", {}):
            t.append(f"⚠️ {zemlja} račun nije pročitan")
    if not citano:
        t.append("⚠️ Narudžbe nisu pročitane (?)")
    return "\n".join(t)


def napravi(token, period, sada):
    """Vrati (tekst poruke, podaci za artefakt)."""
    naslov = "jucer" if period == "yesterday" else "danas do sada"
    redovi_poruke, oznake, podaci = [], [], {"vrijeme": sada.isoformat(timespec="minutes"), "period": period, "racuni": {}}
    dan = sada.date() - timedelta(days=1) if period == "yesterday" else sada.date()
    narudzbe_sve = narudzbe.procitaj(dan)
    narudzbe_redovi = []
    for zemlja, racun in RACUNI.items():
        ins, g1 = ad_setovi_insights(token, racun, period)
        akt, g2 = aktivni_ad_setovi(token, racun)
        odb, g3 = odbijene_reklame(token, racun)
        rac = stanje_racuna(token, racun)
        podaci["racuni"][zemlja] = {"insights": ins, "aktivni": akt, "odbijene": odb,
                                    "racun": {k: v for k, v in rac.items() if k != "id"}}
        uk = sum(r["potrosnja"] for r in ins)
        ukr = sum(r["razgovori"] for r in ins)
        redovi_poruke.append(f"{zemlja} {naslov}: {km(uk)} USD, {ukr} razg, "
                             + (f"{km(uk / ukr)} po razg" if ukr else "nema razgovora"))
        nz = narudzbe_sve.get(zemlja)
        if nz and "greska" not in nz:
            n = nz["dan"]
            narudzbe_redovi.append(f"{zemlja}: {n} narudzbi {naslov} (promet {km(nz['promet_dan'])} {nz['valuta']}), "
                                   + (f"{km(uk / n)} USD po narudzbi" if n else ("potroseno bez narudzbe" if uk else "nema potrosnje"))
                                   + f"; zadnjih 7 dana {nz['sedmica']} narudzbi, promet {km(nz['promet_sedmica'])} {nz['valuta']}")
            podaci["racuni"][zemlja]["narudzbe"] = nz
        elif nz:
            narudzbe_redovi.append(f"{zemlja}: Sheet nije procitan ({nz['greska']})")
            oznake.append(f"{zemlja} dio nije procitan: Sheet narudzbi ({nz['greska']})")
        for r in sorted(ins, key=lambda r: -r["potrosnja"]):
            pr = km(r["po_razgovoru"]) if r["po_razgovoru"] is not None else "nema"
            redovi_poruke.append(f"  {r['ad_set'][:28]}: {km(r['potrosnja'])} USD, CPM {km(r['cpm'])}, CTR {km(r['ctr'])}%, "
                                 f"CPC {km(r['cpc'])}, frekv {km(r['frekvencija'])}, {r['razgovori']} razg, {pr} po razg")
            if r["frekvencija"] > FREKV_PRAG:
                oznake.append(f"{zemlja} {r['ad_set'][:28]}: frekvencija {km(r['frekvencija'])} (iznad 3)")
        potrosnja_po_id = {r["adset_id"]: r["potrosnja"] for r in ins}
        for a in akt:
            if potrosnja_po_id.get(a.get("id"), 0) == 0:
                oznake.append(f"{zemlja} {a.get('name', '')[:28]}: aktivan, potrosnja 0 ({naslov})")
            for ime, kraj in (("ad set", a.get("end_time")), ("kampanja", (a.get("campaign") or {}).get("stop_time"))):
                dana = kraj_za(kraj, sada)
                if dana is not None and 0 <= dana <= KRAJ_DANA:
                    oznake.append(f"{zemlja} {a.get('name', '')[:28]}: {ime} zavrsava {kraj[:10]} (za {dana:.1f} dana)")
        for o in odb:
            oznake.append(f"{zemlja} reklama {o.get('name', '')[:30]} ({(o.get('adset') or {}).get('name', '')[:20]}): "
                          f"{o.get('effective_status')}")
        if "greska" in rac:
            redovi_poruke.append(f"  racun: nije procitan ({rac['greska'][:80]})")
        else:
            st = STATUS_RACUNA.get(rac.get("account_status"), rac.get("account_status"))
            dio = [f"racun {st}"]
            if rac.get("amount_spent") is not None:
                dio.append(f"potroseno ukupno {km(int(rac['amount_spent']) / 100)} {rac.get('currency', '')}")
            if rac.get("spend_cap") not in (None, "0", 0):
                dio.append(f"limit {km(int(rac['spend_cap']) / 100)}")
            if rac.get("balance") not in (None, "0", 0):
                dio.append(f"dug za naplatu {km(int(rac['balance']) / 100)}")
            redovi_poruke.append("  " + ", ".join(dio))
            if rac.get("account_status") not in (1, None):
                oznake.append(f"{zemlja} racun: {st}")
            nov = novac(rac, uk if period == "yesterday" else 0)
            podaci["racuni"][zemlja]["novac"] = nov
            if nov:
                redovi_poruke.append(f"  uplaceno preostalo {km(nov['ostalo_usd'])} USD"
                                     + (f", oko {km(nov['dana'])} dana" if nov["dana"] is not None else ""))
                if nov["dana"] is not None and nov["dana"] < 2:
                    oznake.append(f"{zemlja} NOVAC: ostalo {km(nov['ostalo_usd'])} USD, manje od 2 dana")
        for g in (g1, g2, g3):
            if g:
                oznake.append(f"{zemlja} dio nije procitan: {g[:90]}")
    tok = rok_tokena(token)
    podaci["oznake"], podaci["token"] = oznake, tok
    podaci["usd_eur"] = kurs_usd_eur()
    return poruka(podaci, narudzbe_sve, sada), podaci


AKCIJA = ("DISAPPROVED", "WITH_ISSUES", "potrosnja 0", "zavrsava", "frekvencija", "racun:", "NOVAC")


def novac(rac, potrosnja_dan):
    """Ostatak uplacenog novca ako ga API daje (spend_cap - amount_spent), i oko koliko dana traje."""
    try:
        cap, potroseno = int(rac.get("spend_cap") or 0), int(rac.get("amount_spent") or 0)
    except (TypeError, ValueError):
        return None
    if cap <= 0:
        return None
    ostalo = (cap - potroseno) / 100
    dana = ostalo / potrosnja_dan if potrosnja_dan > 0 else None
    return {"ostalo_usd": round(ostalo, 2), "dana": round(dana, 1) if dana is not None else None}


def javni_izlaz(podaci):
    """Za m4/oznake.json u JAVNOM repou: samo Meta brojke i oznake. Nista iz Sheeta (narudzbe) ne ide ovdje."""
    out = {"vrijeme": podaci["vrijeme"], "period": podaci["period"], "token": podaci.get("token"),
           "oznake": [o for o in podaci["oznake"] if "Sheet" not in o],
           "akcija": [o for o in podaci["oznake"] if "Sheet" not in o and any(a in o for a in AKCIJA)],
           "racuni": {}}
    for z, r in podaci["racuni"].items():
        rac = r.get("racun", {})
        out["racuni"][z] = {
            "racun": {k: rac.get(k) for k in ("account_status", "currency", "amount_spent", "spend_cap", "balance")},
            "novac": r.get("novac"),
            "ad_setovi": [{k: x[k] for k in ("adset_id", "ad_set", "kampanja", "potrosnja", "razgovori", "frekvencija",
                                              "cpm", "ctr", "cpc")} for x in r.get("insights", [])],
            "aktivni": [{"id": a.get("id"), "ime": a.get("name"), "kraj": a.get("end_time"),
                         "kampanja_kraj": (a.get("campaign") or {}).get("stop_time"),
                         "dnevni_budzet": a.get("daily_budget"), "ukupni_budzet": a.get("lifetime_budget")}
                        for a in r.get("aktivni", [])],
        }
    return out


def telegram(tekst):
    tok, cid = os.environ.get("TELEGRAM_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not tok or not cid:
        print("nema TELEGRAM_TOKEN ili TELEGRAM_CHAT_ID, poruka nije poslana")
        return False
    data = urllib.parse.urlencode({"chat_id": cid, "text": tekst[:4000], "parse_mode": "HTML",
                                   "disable_web_page_preview": "true"}).encode()
    with urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data=data, timeout=30) as r:
        return bool(json.load(r).get("ok"))


def uporedi(token, period):
    """Brojke po ad setu za poredenje sa Ads Managerom (samo citanje, samo ispis, bez Telegrama)."""
    out = {}
    for zemlja, racun in RACUNI.items():
        ins, g = ad_setovi_insights(token, racun, period)
        out[zemlja] = {"greska": g, "ad_setovi": {r["adset_id"]: {k: r[k] for k in (
            "ad_set", "potrosnja", "prikazi", "cpm", "ctr", "cpc", "frekvencija", "razgovori")} for r in ins}}
    return out


def main(argv):
    if "--uporedi" in argv:
        token = os.environ.get("META_TOKEN", "").strip()
        period = argv[argv.index("--uporedi") + 1] if len(argv) > argv.index("--uporedi") + 1 else "last_7d"
        print(json.dumps(uporedi(token, period), ensure_ascii=False))
        return 0
    pravi = "--pravi" in argv  # 4.12.2026: pravi rad poslije poredenja 7 dana sa Ads Managerom (98 od 98 isto)
    if "--test" not in argv and not pravi:
        print("M4: --test ili --pravi")
        return 2
    token = os.environ.get("META_TOKEN", "").strip()
    if not token:
        print("NEMA META_TOKEN")
        return 1
    sada = datetime.now(TZ)
    vece = "--vece" in argv or ("--jutro" not in argv and sada.hour >= 14)
    tekst, podaci = napravi(token, "today" if vece else "yesterday", sada)
    tekst = tekst.replace("–", " do ").replace("—", ", ")
    if pravi:
        nivo = "UPOZORENJE" if any(k in o for o in podaci["oznake"] for k in ("DISAPPROVED", "racun:", "NOVAC")) else "INFO"
        os.makedirs("m4", exist_ok=True)
        with open("m4/oznake.json", "w", encoding="utf-8") as f:
            json.dump(javni_izlaz(podaci), f, ensure_ascii=False, indent=1)
    os.makedirs("m4-izlaz", exist_ok=True)
    with open("m4-izlaz/m4.json", "w", encoding="utf-8") as f:
        json.dump(podaci, f, ensure_ascii=False, indent=1)
    if os.environ.get("GITHUB_ACTIONS"):
        # javni repo: logovi su javni, pa u log ide samo sazetak (brojke idu samo na Telegram)
        greske = [o for o in podaci["oznake"] if "nije procitan" in o]
        print(f"{tekst.splitlines()[0]}; ad setova {sum(len(r['insights']) for r in podaci['racuni'].values())}, "
              f"oznaka {len(podaci['oznake'])}, dijelova nije procitano {len(greske)}; {podaci['token']}")
        for g in greske:
            print(g)
    else:
        print(tekst)
    if "--suho" in argv:
        return 0
    if not os.environ.get("TELEGRAM_TOKEN") or not os.environ.get("TELEGRAM_CHAT_ID"):
        print("TELEGRAM_TOKEN ili TELEGRAM_CHAT_ID nije postavljen u Secrets; izvjestaj napravljen, poruka nije poslana")
        return 0
    return 0 if telegram(tekst) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
