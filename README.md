# Gloria objave na Threads

Automatski objavljuje Gloria Parfemi objave na Threads profile gloriaparfemiba i gloriaparfemirs.

- `plan.json`: sve objave (profil, vrijeme po Sarajevu, slika ili samo tekst).
- `slike/`: slike za objave.
- `objavljeno.json`: sta je vec objavljeno, popunjava se samo.
- Tokeni su u Settings > Secrets and variables > Actions: `THREADS_TOKEN_BA` i `THREADS_TOKEN_RS`.

Objave idu u 10, 12, 15 i 20 sati. GitHub zna kasniti 5 do 15 minuta.

## Dodano 30.11.2026
- objavi.py sada objavljuje i FB i IG: u plan.json objava sa "kanal": "fb" ili "ig" (zadano threads). Treba secret META_TOKEN.
- izvjestaj.py + workflow "Izvjestaj reklama" (08:40 i 19:40): potrosnja i razgovori po grupi u izvjestaji/zadnji.md.
- pravila.py + workflow "Postavi Meta pravila" (rucno, jednom): automatsko gasenje losih grupa.
- Secret META_TOKEN: dugi korisnicki Meta token (pages_manage_posts, pages_read_engagement, instagram_basic, instagram_content_publish, ads_read, ads_management). Vrijednost nikad u repo.

## Dodano 4.12.2026 (M4, TEST)
- m4.py + workflow "M4 reklame TEST" (08:50 i 20:50): po ad setu potrosnja, CPM, CTR, CPC, frekvencija, razgovori, cijena po razgovoru; oznake (odbijene reklame, aktivno bez potrosnje, kraj kampanje za 2 dana, frekvencija iznad 3, stanje racuna). Samo cita; poruka "TEST:" na Telegram. Rezultat se ne sprema u repo.
- Secrets: TELEGRAM_TOKEN i TELEGRAM_CHAT_ID (bot dezurni). Narudzbe iz Sheeta se ne citaju ovdje.
- meta_plan.py (M5, 4.12.2026): plan sedmice -> FB i IG stavke za objavi.py (`napravi`) i suha proba bez objavljivanja (`suho`). Stavke se u plan.json dodaju tek kad se za te dane ugasi zakazivanje u Business Suiteu (nikad dvaput ista objava).
