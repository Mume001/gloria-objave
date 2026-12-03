"""Upozorenje kad plan objava ima manje od 2 dana unaprijed.

python zaliha.py   -> ispis po profilu; izlaz 1 ako je bilo koji profil (BA, RS) ispod praga.
Workflow "Zaliha objava" tada pada (crven), a GitHub šalje mail. Provjere reklama 09:01 i 20:04 čitaju isti plan.
"""
import json
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

PRAG_SATI = 48
tz = ZoneInfo("Europe/Sarajevo")
sada = datetime.now(tz)
plan = json.load(open("plan.json", encoding="utf-8"))
zadnja = {}
for o in plan:
    kada = datetime.fromisoformat(o["kada"]).replace(tzinfo=tz)
    p = o["profil"]
    if p not in zadnja or kada > zadnja[p]:
        zadnja[p] = kada
malo = []
for p in ("BA", "RS"):
    k = zadnja.get(p)
    sati = (k - sada).total_seconds() / 3600 if k else -1
    print(f"{p}: zadnja objava {k:%d.%m. %H:%M}" if k else f"{p}: nema objava", f"({sati / 24:.1f} dana unaprijed)")
    if sati < PRAG_SATI:
        malo.append(p)
if malo:
    print("UPOZORENJE: plan objava ima manje od 2 dana za", ", ".join(malo) + ". Pripremi sljedeću sedmicu.")
    sys.exit(1)
print("OK")
