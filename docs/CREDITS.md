# Raków — źródła i licencje

- **Rzeźba terenu, LiDAR (nalot 29.06.2023), ortofotomapa, budynki 3D, BDOT10k, EGiB (obrysy budynków i granice działek)**: Główny Urząd Geodezji i Kartografii, geoportal.gov.pl. Dane przetworzone: przycięte, uproszczone, zamienione na modele i tekstury.
- **Drogi, nazwy, obiekty**: © autorzy OpenStreetMap, licencja ODbL 1.0, https://www.openstreetmap.org/copyright
- **Tekstury i niebo**: Poly Haven, CC0 1.0, https://polyhaven.com (przeskalowane, skorygowane barwnie)
- **Silnik 3D**: three.js r188, licencja MIT, https://threejs.org
- **Budynki, auta, roślinność, płoty, rekwizyty**: modele własne, wykonane w Blenderze na potrzeby gry. Zdjęcia z Google Street View, YouTube i internetu służyły wyłącznie do porównań i nie ma ich w grze.
- Samochód jest własnym modelem inspirowanym Audi A4 B6 Avant; gra nie jest związana z Audi AG ani z firmami, których nazwy widnieją na szyldach. Postacie są fikcyjne.
- Wyjątek: `game/assets/tex/bagaznik.webp` (pudełka i saszetki z zielonego Audi) powstał ze zdjęcia produktu Durex dostarczonego przez autora gry. Zdjęcie i znak towarowy należą do właściciela marki; brak licencji, gra nie jest z nią związana.

## Postacie (game/assets/people/*) — agent „people”
- **MPFB 2.0.18** (dodatek Blendera, GPL-3.0-or-later), tylko jako narzędzie; pobrany z https://extensions.blender.org/add-ons/mpfb/ do izolowanego profilu `data/raw/blender_user`. Wygenerowane modele nie dziedziczą licencji GPL (zasoby bazowe MPFB/MakeHuman są CC0).
- **Zasoby MakeHuman / MPFB, CC0** (siatka bazowa, rig `game_engine` z wagami, skóry, oczy, brwi, rzęsy, włosy, ubrania, buty, czapka), z https://files.makehumancommunity.org/asset_packs/ :
  - makehuman_system_assets (MakeHuman team): skóry young_caucasian_male(2), middleage_caucasian_female/male, old_caucasian_female/male; male_casualsuit02/05/06, male_worksuit01, shoes01/04/05/06, short01/02/04, ponytail01, eyebrows, eyelashes01, low-poly eyes
  - shirts01 / skirts01 / dress01 / shoes01 (Margaret Toigo): toigo_fisherman_sweater, toigo_long_full_skirt, toigo_camisole_dress_with_full_skirt, toigo_ballet_flats, toigo_mj_cloth_shoes
  - hats01 (jujube): jujube_newsboy_cap
  - druga partia mieszkańców: skóry young_caucasian_female(2); female_casualsuit01/02, female_elegantsuit01, male_casualsuit01/03/04, włosy long01 i braid01, brwi i buty z makehuman_system_assets; namuhekam_male_polo_shirt, toigo_basic_tucked_t-shirt (shirts01); toigo_wool_pants (pants01); toigo_shift_dress (dress01); toigo_skirt_with_lace_ruffle (skirts01); toigo_ballet_flats, toigo_flats (shoes01) — wszystkie CC0
  - Licencja każdego użytego zasobu sprawdzona w metadanych paczek (`packs/*.json`: „CC0”).
- Kolory ubrań, wzory (kwiaty, tweed), zarost, chusta i torba na zakupy: własne (`blender/people*.py`).
- **Mocap**: CMU Graphics Lab Motion Capture Database (http://mocap.cs.cmu.edu), konwersja BVH B. Hahne (cgspeed), kopia https://github.com/una-dinosauria/cmu-mocap ; pliki `07_01`, `08_04`, `35_01`, `91_22`, `91_29` (chód gracza i przechodniów), `09_02` (trucht), `16_46` (sprint, po przeskalowaniu kroku); ruch bioder, tułowia, ramion i łuk stóp przeniesiony na szkielet postaci. Warunki: wolno używać, także w produktach; nie wolno odsprzedawać samych danych. „The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217.”

<!-- audio:start -->
## Dźwięk

Nagrania terenowe przycięte, zapętlone, filtrowane i zmiksowane przez `tools/audio_build.py`.
Silnik to synteza granularna z zapłonów nagrania biegu jałowego diesla (Kia Carnival 2.9);
nagranie VW Passat B5 1.9 TDI służyło do porównania widma w `tools/audio_verify.py`.
Bocian, turbina, wiatr przy jeździe, uderzenia, zawieszenie i koła na bruku są syntetyczne
(częściowo z domieszką poniższych nagrań).

| Plik źródłowy | Tytuł | Autor | Licencja | URL |
|---|---|---|---|---|
| bsb0133 | Tractor #2 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/tractor-2-s0133.html |
| bsb0135 | Church Bell | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/church-bell-s0135.html |
| bsb0257 | Recent car horn #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/recent-car-horn-1-s0257.html |
| bsb0283 | Rooster Song | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/song-of-rooster-s0283.html |
| bsb0440 | Cock Song #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/cock-song-1-s0440.html |
| bsb0505 | Car, Interior, 80km/h | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/car-interior-80km-h-s0505.html |
| bsb0510 | Footsteps on gravels #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/steps-on-gravels-s0510.html |
| bsb0514 | Footsteps, Shoe on Concrete | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/footsteps-shoe-on-concrete-s0514.html |
| bsb0606 | Step, Shoe on Stone Staircase | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/step-shoe-on-stone-staircase-s0606.html |
| bsb0616 | Creaking metallic door | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/creaking-metallic-door-s0616.html |
| bsb0659 | Wind in a Tree | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/wind-in-a-tree-s0659.html |
| bsb0683 | Grinding metal gate | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/grinding-metal-gate-s0683.html |
| bsb0691 | Pond in a Field | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/pond-in-a-field-s0691.html |
| bsb0854 | Steps in the short grass | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/steps-in-the-short-grass-s0854.html |
| bsb0864 | Brooklet | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/brooklet-s0864.html |
| bsb0904 | Wind in the Trees | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/forest-wind-in-the-trees-s0904.html |
| bsb0916 | Barking dog #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/barking-dog-s0916.html |
| bsb0967 | Big diesel engine | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/big-diesel-engine-s0967.html |
| bsb0997 | Frogs #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/frogs-1-s0997.html |
| bsb1015 | Swallows #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/swallows-1-s1015.html |
| bsb1020 | Field cricket | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/field-cricket-s1020.html |
| bsb1104 | Synthetic Coat Rubbed | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/synthetic-coat-rubbed-s1104.html |
| bsb1253 | Steps in the Grass, Slow | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/steps-in-the-grass-slow-s1253.html |
| bsb1276 | Car door #2 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/car-door-2-s1276.html |
| bsb1284 | Bike on gravel (MTB) #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/bike-on-gravel-mtb-1-s1284.html |
| bsb1286 | Car on a Road | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/car-on-a-road-s1286.html |
| bsb1318 | Fast Steps on Concrete | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/fast-steps-on-concrete-s1318.html |
| bsb1512 | Car trunk #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/car-trunk-1-s1512.html |
| bsb1515 | Steps on a Wooden Floor #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/steps-on-a-wooden-floor-1-s1515.html |
| bsb1529 | Splash, Small #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/splash-small-1-s1529.html |
| bsb1530 | Splash, small #2 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/splash-small-2-s1530.html |
| bsb1531 | Splash, small #3 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/splash-small-3-s1531.html |
| bsb1532 | Splash, small #4 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/splash-small-4-s1532.html |
| bsb1533 | Splash, small #5 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/splash-small-5-s1533.html |
| bsb1534 | Splash, small #6 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/splash-small-6-s1534.html |
| bsb1835 | Jumping on concrete #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/jumping-on-concrete-1-s1835.html |
| bsb1837 | Jumping on dirt road #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/jumping-on-dirt-road-1-s1837.html |
| bsb1839 | Jumping on Grass #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/jumping-on-grass-1-s1839.html |
| bsb1841 | Jumping on wooden pontoon #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/jumping-on-wooden-pontoon-1-s1841.html |
| bsb1859 | Evening Birds | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/evening-birds-s1859.html |
| bsb1911 | Countryside #3 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/countryside-3-s1911.html |
| bsb2358 | Metal barrier: Closure #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/grinding-metal-barrier-closure-1-s2358.html |
| bsb2371 | Screeching Tires #4 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/screeching-tires-4-s2371.html |
| bsb3100 | Handbrake, activated #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/handbrake-activated-1-s3100.html |
| bsb3104 | Handbrake, released #1 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/handbrake-released-1-s3104.html |
| bsb3107 | Car turn signals #2 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/car-turn-signals-2-s3107.html |
| bsb3216 | Footsteps on Gravels #4 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/footsteps-on-gravels-4-s3216.html |
| bsb3476 | Common Blackbird #3 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/common-blackbird-3-s3476.html |
| bsb3486 | Common Blackbird #13 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/common-blackbird-13-s3486.html |
| bsb3503 | Common Blackbird #30 | Joseph Sardin (BigSoundBank) | CC0 1.0 | https://bigsoundbank.com/common-blackbird-30-s3503.html |
| passat | Volkswagen Passat B5 1.9 TDI (remapped, 185 hp) - engine and exhaust sound (YouTube 12P7SQ 48k4).opus | tomeko0o3769 (YouTube) | CC BY 3.0 | https://commons.wikimedia.org/wiki/File:Volkswagen_Passat_B5_1.9_TDI_%28remapped%2C_185_hp%29_-_engine_and_exhaust_sound_%28YouTube_12P7SQ_48k4%29.opus |
| sparrow1 | House Sparrow 202279702.wav | *ngoomie | CC0 | https://commons.wikimedia.org/wiki/File:House_Sparrow_202279702.wav |
| sparrow2 | Joseph Sardin - Passer domesticus tschilp call.oga | Joseph Sardin | CC0 | https://commons.wikimedia.org/wiki/File:Joseph_Sardin_-_Passer_domesticus_tschilp_call.oga |
<!-- audio:end -->

## Facade engine (blender/facades.py)

| What | Source | Licence |
|---|---|---|
| Sign fonts: PT Sans Bold, PT Serif Bold (ParaType), Pacifico (tools/fonts/, turned into geometry) | https://github.com/google/fonts | SIL OFL 1.1 (tools/fonts/OFL.txt) |
| Texture `stone_white` (white rubble masonry) | procedural, tools/make_stone.py | own work |

