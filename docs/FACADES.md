# Wierne domy: opis kazdego budynku i ogrodzenia ze Street View

Gracz tu mieszka. Porownuje gre z Google Maps dom po domu. Domy z generatora losowego ("dowolny bialy dom") to PORAZKA.
Wzorzec bledu: przy (-46,-176) stoi bialy dom nr 20 ze szczytem do ulicy, balkonem, markiza i murem z bialego kamienia z kutymi przeslami,
a gra pokazywala bezimienny dom z plotem betonowym.

## Zrodla i zasady
- Zdjecia Google tylko do ogladania i mierzenia. Zrzuty trzymaj w scratchpadzie, NIGDY w `game/`, nie jako tekstury. Bez nazwisk, twarzy, tablic rejestracyjnych, prywatnych tabliczek.
  Szyldy sklepow: nazwa sklepu i kolory TAK (widoczne publicznie), logotypow graficznych nie kopiuj, daj sam napis w podobnym kroju.
- Czego nie widac, tego nie zmyslaj jako pewne: wpisz `"src":"guess"` przy scianie i prosty, spokojny wariant.
- Ortofoto (`tools/orto_crop.py X N BOK out.jpg`) jest prawda o OBRYSIE, dachu i tym, czy budynek w ogole stoi. Ewidencja ma bledy: obrysy przesuniete o 1-3 m, budynki, ktorych nie ma, brakujace domy.
  Uwaga: ortofoto pokazuje krawedz DACHU (okap wystaje 0.4-0.9 m), sciany sa wezsze.

## Pomiar (`tools/sv_measure.py`, przyklad w naglowku pliku)
1. Chrome: `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=LAT,LON&heading=H&pitch=-5&fov=90`, odczekaj 5 s, zrzut z `save_to_disk`.
   Po zaladowaniu adres karty (widac go w "Tab Context") ma postac `@LAT,LON,..a,90y,35h,85t`: h = kierunek, t = nachylenie (90 = poziomo).
   `90y` to PIONOWY kat widzenia (sprawdzone). Rozmiar zrzutu podaj jako `size`.
2. `View(lat,lon,h,t,size)`, potem `fit()` na 2-4 pewnych pionowych krawedziach budynkow (x,n z ortofoto). Pozycja z adresu myli sie o 1-3 m. Residua po fit < 6 px.
   Gdy sie nie zgadza, zly jest zwykle obrys: popraw go z ortofoto.
3. `wall(a,b,px,py)` daje u (metry od a) i wysokosc bezwzgledna H kazdego okna, drzwi, balkonu, okapu, szyldu. `ground`/`at_height` daje polozenie plotu i slupkow.
4. Kontrola: ten sam kadr w grze `node tools/shot.mjs out "$(v.shot())" --size=1483x812` obok zdjecia. (jedna przegladarka headless naraz: uzyj blokady `tools/lock.sh`)

## Format: `data/facades/<strefa>.json`
Wysokosci `z`,`eave`,`ridge` sa BEZWZGLEDNE (H, jak w calym projekcie). Kolory sRGB z oka, w swietle dziennym, bez cienia. Dlugosci w metrach.
```json
{"zone":"pagowiec","remove":["260416_2.0115.5081_BUD"],
 "buildings":[{
  "id":"pagowiec_20", "replaces":["260416_2.0115.5082_BUD"], "note":"nr 20, bialy, szczyt do ulicy",
  "ring":[[x,n],...],                       
  "ground":4.9,                             
  "roofs":[{"poly":[[x,n]x4],"model":"gable_u|gable_v|hip|half_hip|shed|flat|mansard","eave":8.9,"ridge":13.7,"over":0.7,"over_gable":0.8,"mat":"roof_tile","col":"#b0343a","high":0,
            "fascia":"#b0343a","soffit":"#e8e4dc","gutter":"#6b2a2a","parapet":false}],
  "wall":{"col":"#f2f0ea","mat":"plaster"}, "plinth":{"h":0.4,"col":"#8a5a4a","mat":"plaster"},
  "faces":{"0":{"src":"sv","wall":{...opcjonalnie inne niz ogolne...},
    "bands":[{"z0":..,"z1":..,"u0":..,"u1":..,"col":"#..","mat":"plaster","d":0.03}],
    "ops":[{"t":"window","u":3.3,"z":9.5,"w":2.0,"h":1.0,"frame":"#3a3c40","panes":[1,1],"transom":0,"curtain":"lace|side|half|blind|none","shutter_box":"#4a4038","shutter":0.0,
            "surround":"#ffffff","sill":"#b9b6ae","grille":"#1c1c1c","arch":false},
           {"t":"door","u":..,"z":..,"w":1.0,"h":2.1,"col":"#8a6a2a","glass":0.3,"steps":4,"step_dir":"front|left|right","canopy":{"w":1.8,"d":1.0,"col":"#..","style":"flat|gable|round"}},
           {"t":"garage","u":..,"z":..,"w":2.6,"h":2.2,"col":"#..","mat":"metal|wood_planks"},
           {"t":"shopwindow","u":..,"z":..,"w":2.4,"h":2.0,"frame":"#..","panes":[2,1],"poster":["#1d8a3c"]}],
    "balconies":[{"u0":2.9,"u1":9.0,"z":8.6,"d":1.2,"rail":"wrought|bars|solid|glass|wood","rail_col":"#1c1c1c","rail_h":1.0,"slab":"#e0ddd4","posts":false,"roof":false}],
    "signs":[{"u0":..,"u1":..,"z0":..,"z1":..,"bg":"#..","fg":"#..","text":"DELIKATESY CENTRUM","font":"sans|serif|script","lit":false}],
    "awnings":[{"u0":..,"u1":..,"z":..,"d":1.0,"col":"#f0ead8","stripe":"#.."}],
    "items":[{"t":"dish|lamp|ac|downpipe|flag_pl|number|meter|vent|bench|flowerbox|ladder","u":..,"z":..,"col":".."}]}},
  "chimneys":[{"x":..,"n":..,"top":14.6,"w":0.5,"d":0.9,"mat":"brick_red","col":"#.."}],
  "dormers":[{"x":..,"n":..,"w":1.6,"h":1.4,"model":"gable|shed|eyebrow","col":"#..","face":0}],
  "skylights":[{"x":..,"n":..,"w":0.8,"h":1.2}],
  "pv":[{"poly":[[x,n]x4]}],
  "extras":[{"t":"porch|veranda|carport|terrace|stairs","poly":[[x,n]..],"z0":..,"z1":..,"col":"#..","mat":".."}]
 }],
 "fences":[{"p":[[x,n],...],"h":1.6,"type":"stone_white|stone_grey|brick|plaster|concrete_panel|bars|wrought|sheet|picket|mesh|hedge|rail","col":"#..","cap":"#..","base":{"h":0.4,"col":"#..","mat":"concrete"},
   "posts":{"every":2.5,"w":0.35,"mat":"stone_white","col":"#..","cap":"#.."},"var":0,"top":"flat|arch|wave",
   "infill":[{"d0":4.0,"d1":5.9,"z":0.9,"type":"wrought","col":"#2a2c30","top":"arch"}]}],
 "gates":[{"a":[x,n],"b":[x,n],"h":1.7,"type":"wrought|bars|sheet|wood|mesh","col":"#..","leaves":2,"top":"arch|flat|concave","posts":{"w":0.45,"mat":"stone_white","h":1.75}}],
 "clear_fences":[[[x,n],...]],              
 "plants":[{"species":"thuja|spruce|juniper|birch|fruit|shrub|hedge|...","x":..,"n":..,"h":2.4}], "clear_plants":[[[x,n],...]],
 "ground":[{"poly":[[x,n],...],"mat":"paving_red|paving|gravel|concrete|grass"}]}
```
- `ring`: obrys SCIAN, przeciwnie do ruchu wskazowek zegara patrzac z gory (pole ze wzoru Gaussa > 0); sciana k biegnie od ring[k] do ring[k+1], patrzac z zewnatrz u rosnie od LEWEJ do prawej.
- `ground`: H gruntu przy wejsciu. `ops[].z` = dol otworu, bezwzglednie.
- `roofs[].poly`: prostokat scian pod polacia (bez okapu); os u = bok poly[0]->poly[1]; `gable_u` = kalenica wzdluz u, `gable_v` = wzdluz v; `shed`: `high` = numer boku, ktory jest wyzej.
- `clear_fences`, `clear_plants`: wielokaty, w ktorych usuwamy to, co postawil generator.
- Kazdy budynek przy ulicy musi miec prawdziwe: obrys, kalenice, okap, dach, kolor, liczbe i polozenie okien, drzwi, balkony, kominy, szyld, ogrodzenie i brame. To wazniejsze niz drobiazgi.

## Ustalenia silnika (blender/facades.py), obowiazuja
- Budowa: `sh tools/facades_build.sh [strefa]`. Porownanie: `sh tools/sv_compare.sh foto.jpg "<View.shot()>" [out.jpg]`. Czytaj linie warn/ERROR (`data/build/facades_cache/<strefa>.log`) i poprawiaj swoje.
- Silnik sprawdza pomiary i wypisuje warn z numerem domu i liczbami (popraw, jesli to pomylka): balkon z ujemnym `rail_h` albo plyta > 0,3 m od progu jego drzwi; prog drzwi/bramy garazowej > 0,4 m nad ziemia bez schodow; sciana "sv" odwrocona od drogi, gdy inna sciana domu na nia patrzy; dach `shed` z wyzsza strona od ulicy.
- `ops[].u` = SRODEK otworu. `u0/u1` i `items[].u` doslownie.
- `roofs[].eave` = wysokosc polaci nad linia SCIANY (nie przy rynnie); `ridge` = szczyt.
- `roofs[].poly` musza razem pokryc caly obrys, inaczej luka dostaje plaska pokrywe.
- drzwi `"steps":0` = bez schodow; brak pola = automatycznie. `grille` zaslania cale okno, chyba ze podasz `"grille_h":0.3`.
- hip/half_hip: kalenica wzdluz dluzszego boku, zmiana przez `"axis":"u"|"v"`.
- Dodatkowe `extras`: porch, veranda, carport, terrace, stairs, solar_heater. Materialy: biblioteka + stone_white, stone_grey, paving_red, siding.
- Plot lub brama na jezdni jest przycinana z ostrzezeniem. Brama na linii plotu wycina w nim otwor.
- Sciana attykowa / szczyt z lukiem nad gzymsem: `faces[k].attics: [{"u0","u1","z0","z1" (dol luku),"rise","col","trim"}]`.
- Attyka/szczyt nad gzymsem: `attics[].shape`: `arch` (domyslnie) | `triangle` | `step` (`"steps":2`) | `curve` (barokowa, wklesle splywy), opcjonalnie `"oculus":0.25`; gdy zaczyna sie ponizej okapu, przerywa okap i rynne.
- Facjata (sciana frontu idzie w gore, wlasny dach dwuspadowy wcina sie w glowny): `faces[k].gables: [{"u0","u1","eave","ridge"}]` (H bezwzgledne; opcj. `col`,`mat`,`over`,`depth`). Okna w facjacie dajesz normalnie w `ops`.
- Inny material na czesci sciany (kamienny szczyt, lata z cegly): `bands: [{"poly":[[u,z],...],"mat":"brick_red","col"}]` albo prostokat `u0,u1,z0,z1` (brak `z0`/`z1` = do ziemi / do dachu, wiec `{"z0":okap,"mat":"stone_white"}` = caly szczyt). Cala sciana: `faces[k].wall`.
- Daszek-plyta bez barierki: `faces[k].canopies: [{"u0","u1","z","d","th","mat","col","brackets":true}]`.
- Mur/plot z wlasnym zwienczeniem: `"coping":{"mat","col","h","over","model":"flat|gable","rise"}`. Daszek z blachy falistej nad plotem: `"roof":{"d0":0.3 (w strone ulicy),"d1":1.2 (w glab),"z0","z1" (wys. nad gruntem przy ulicy / w glebi),"s0","s1","col","mat":"roof_corrugated"}`.
- Obiekty wolnostojace, lista `"structures"` na gorze pliku: `{"type":"gazebo","x","n","r","sides":6,"rot" (stopnie),"h" (podloga-okap),"roof_h","col","roof_col","roof_mat","open" (nr boku z wejsciem),"rail":true,"well":{"r","h","mat","col"}|true}`, `{"type":"well","x","n","r","h","mat","col","roof":true,"roof_col"}`, `{"type":"pv_ground","poly":[4 rogi; bok 0-1 = nizszy],"h":0.6,"tilt":30,"rows"}`.
- Material `"siding"`: poziome deski elewacyjne w dowolnym kolorze (bialy tez).
- `"curtain":"none"` = goly ciemny szyb z rama, slupkami (`panes`, `transom`) i odblaskiem. Brak pola = lekka zaslonka.
- Typy `"slat_h"` (poziome lamele, metalowe lub `"mat":"wood"`) i `"plank_wavy"` (faliste deski poziome miedzy slupkami, np. betonowymi w `posts`) dzialaja w `fences`, `gates` i `infill`.
- `"ground"` (dalej "latka"): `mat` = `paving_red|paving|paving_slabs|concrete|gravel|sand|dirt|grass`, opcj. `col`. Dziala wszedzie, takze daleko od drogi. `grass|sand|gravel|dirt` rysuja sie w teksturze terenu z poszarpana, miekka krawedzia. Bruk i beton sa PRZYCINANE rowno do krawedzi jezdni (`"over_road": true` wylacza przycinanie); miekkie maty moga zachodzic na jezdnie i leza wtedy na niej. Kazda latka zdejmuje pod soba podniesiony chodnik generatora; bruk/beton zostawia przy jezdni kraweznik, miekkie nie (`"keep_kerb": true|false`). Przyklad: `{"mat":"sand","poly":[[-78,208],[-72,208],[-72,212],[-78,212]]}`.
- Chodniki i krawezniki generatora, lista `"walks"` na gorze pliku. Obszar: `"poly":[[x,n],...]` ALBO odcinek drogi `"road":"Kościelna","from":[x,n],"to":[x,n],"side":"left|right|both"` (left/right patrzac od `from` do `to`; `width` = ile metrow poza jezdnie, domyslnie 4). Co zrobic, `"to_mat"`: `slabs_old` (stare plyty betonowe) | `blocks_yellow` | `blocks_red` | `blocks_grey` (inny material/kolor; opcj. `col`, `h` = wysokosc) albo `remove` | `grass` | `sand` | `gravel` | `dirt` | `earth` (chodnik znika; `"kerb": true` zostawia sam kraweznik). Zmienia tylko istniejacy chodnik (nowy kladz latka `ground`). Pozniejszy wpis wygrywa, latka `ground` wygrywa z `walks`. Przyklad: `{"road":"Kościelna","from":[-43,210],"to":[-49,198],"side":"both","to_mat":"slabs_old"}`.
- Wlasny kraweznik: `"kerb":[[x,n],...]` (albo lista takich linii) na gorze pliku lub w latce.
- Slupy: `"poles":[{"x","n","h":9,"type":"wood|wood_a|concrete|concrete_a|concrete_lattice","lamp":false,"wire":"next"}]`. `wood_a`/`concrete_a` = slup w ksztalcie A, `concrete` (= `concrete_round`) pojedynczy, `concrete_lattice` kratowy; `lamp` = ramie z lampa w strone drogi. Przewody: `"wire":"next"` (do nastepnego slupa na liscie) albo `"wire_to":[x,n]`. Najblizszy slup generatora (do 12 m) przenosi sie w to miejsce razem ze swoimi przewodami, wtedy `wire` nie jest potrzebne (dodalby drugi komplet). Przyklad: `{"x":-70,"n":231,"type":"concrete","h":8.5,"lamp":true,"wire":"next"}`.
- Usuniecie slupow generatora wzdluz odcinka: `"clear_poles":[[[x,n],[x,n],...]]` (lista lamanych; znika wszystko w pasie 3,5 m od linii). Przyklad: `"clear_poles":[[[-90,231],[-60,233]]]`.
- `"clear_props":[wielokat,...]` usuwa slupy, latarnie, wlazy, hydranty itp. generatora (przewody przez usuniety slup sa laczone miedzy sasiadami). Slup w bramie lub w nowym domu i wlaz w pasie trawy znikaja same.
- Klucze `replaces`/`remove` dla domow i plotow z blender/podole10.py: `"podole:<osm way id>"` (nie dotyczy samego Podola 10, jego podworka i bramy). Plot wokol takiego domu usun dodatkowo przez `clear_fences`.
- Kolory podawaj tak, jak sa na zdjeciu (hex). Silnik sam je koryguje pod swiatlo gry (mniej nasycone, chlodniejsze) - nie kompensuj tego recznie.
- Okno bez `curtain` dostaje lekka zaslonke lub rolete i odbicie nieba. Szyld schowany pod okapem silnik obniza i pisze warn. PV i okna polaciowe leza na jednej polaci; moduly wystajace poza kalenice/naroze sa pomijane (warn).

## Elementy dodane w rundzie 5 (po jednym przykladzie)
- Przeszklona weranda: `{"t":"veranda","poly":[4 rogi],"z0","z1","glazed":true,"sill":0.9,"frame":"#eeeeea","door":0 (nr boku z drzwiami),"col"}` w `extras`.
- Brama/furtka ze sztachet, tez z falistym gornym brzegiem: `{"a":[x,n],"b":[x,n],"h":1.5,"type":"picket","top":"wave|arch|flat","col":"#7a4a2a"}`.
- Plot z desek na skos / w jodelke (dziala w `fences`, `gates`, `infill`): `{"p":[..],"h":1.5,"type":"diagonal|herringbone","mat":"wood","col":"#8a5a30"}`.
- Azurowe betonowe przesla (kolka, gora w luk): `{"p":[..],"h":1.5,"type":"concrete_openwork","col":"#c4c0b4","hole":0.09 (promien)}`.
- Betonowe przesla z krata na skos (romby, pelna dolna czesc, gora w luk): `{"p":[..],"h":1.5,"type":"concrete_openwork","pattern":"lattice","col":"#e8e6e0"}`.
- Siatka (`"type":"mesh"`) widoczna z daleka: `"wire":0.008` (promien drutu, domyslnie 0.0045), `"cell":0.09` (oczko, domyslnie 0.12).
- Furtka w lukowym portalu z cegly/kamienia, pole `portal` w bramie: `{"a","b","h":1.8,"type":"wood","top":"arch","portal":{"mat":"brick_red|stone_white","col","w":0.4 (filar),"d":0.45,"rise","h","cap"}}`.
- Lukarna z kilkoma oknami albo z oknem trojkatnym: `{"x","n","w":3.0,"h":1.1,"windows":3}` / `{"x","n","w":2.2,"h":1.3,"window":"triangle"}`.
- Niesymetryczny dach dwuspadowy (w czesci `roofs`, `gable_u|gable_v`): `"ridge_off":1.2` (kalenica przesunieta od srodka, m), `"eave2":6.2` (okap po tej stronie, H).
- Pionowa roleta z blachy (okno): `"shutter":1.0,"shutter_style":"vertical","shutter_col":"#a8acb0"`; brama z blachy trapezowej: `{"t":"garage",..,"mat":"corrugated","col"}`.
- Podniesiona klapa z desek bez rampy (np. na strych): `{"t":"hatch","u":4.2,"z":6.4,"w":1.2,"h":1.0,"col"}`. Brama garazowa bez rampy: `"ramp": false`.
- Materialy scian: `"mat":"block_aerated"` (tez `aerated`) = bloczki gazobetonu; `"plaster_peeled"` (tez `peeled`) = odpadajacy tynk z kamieniem pod spodem (`col` = kolor tynku).
- Dachy: `roof_gloss` = nowa lakierowana blachodachowka, `roof_satin` = starsza, matowa (ten sam relief), `roof_tile` = tylko prawdziwa dachowka ceramiczna/betonowa, `roof_metal` = blacha trapezowa. Wybor dla juz opisanych domow: data/roof_finish.json (tools/roof_finish.py, uruchamiany przez facades_build). W nowych opisach wpisuj od razu wlasciwy material.
- Kostka brukowa prostokatna: `ground` z `"mat":"paving_blocks"` (domyslnie bezowa; `col`), `"rot"` = obrot wzoru w stopniach od wschodu, `"border":{"w":0.2,"col"}` lub `true` = ciemniejsza obwodka. Pod brukiem (z marginesem 0,5 m) nie rosnie trawa. Tekstury roof_gloss i paving_blocks: `tools/make_surfaces.py`.
- Lakierowana blachodachowka (polysk, rzedy co 35 cm, fale co 19 cm): `"mat":"roof_gloss"`. Plot: podmurowka z lupanych bloczkow `"base":{"h":0.5,"mat":"split_block","col"}`; wysokosc deski/przerwa w `slat_h`: `"board":[0.14,0.035]`. Balkon: `"belly":0.14` (brzuchate tralki), `"key":true` (meander), `"slab_th":0.2`, `"columns":[{"u":5.8,"d":0.95,"r":0.16}]` (okragle kolumny pod plyta). Drzwi: `"lites":[[[fx,fz],..]]` (dodatkowe szybki w ulamkach otworu). Okno: `"curtain":"zebra"` (roleta dzien-noc). Skrzynka na listy/domofon na plocie: `"boxes":[{"s":m od poczatku,"z","w","h","out","col"}]`. Koniec platwi pod okapem: item `{"t":"beam","u","z","len":0.7}`.
- Slupki z lupanych bloczkow: `"posts":{"mat":"split_block","w":0.32,"every":1.7,"col"}`. Nierowne faliste deski: `"type":"plank_wavy"`.
- Okna: `curtain` = `lace|side|half|blind|none`; jawna wartosc wygrywa. `lace` ma kilka ukladow (cala, rozsunieta, na pol okna, odsunieta w bok). Bez `curtain` silnik losuje (stale dla danego okna) ciemna szybe, firanke, zaslony albo rolete.
- Altana/studnia (`structures`): `"post"` = grubosc slupa, `"floor_h":0` = bez podlogi, w `well`: `"cover":true,"cover_col"`.

## Dodane w rundzie 6
- Latarnie uliczne (lista `poles`): `"type":"lamp_curved"` (szary stalowy slup z gietym wysiegnikiem) albo `"lamp_grey"` (wysiegnik prosty); opcj. `h` (domyslnie 7.5), `dir` (kierunek wysiegnika, stopnie od polnocy; domyslnie w strone drogi), `signs`: `[{"sign":"curve_right|curve_left|children|limit20|limit40|priority|yield|stop|crossing|school|bus","z":3.0,"face":130 (azymut, w ktory patrzy tarcza)}]`. Bez przewodow; slup/latarnia generatora w promieniu 4 m znika. Przyklad: `{"x":8,"n":297,"type":"lamp_grey","signs":[{"sign":"limit20","z":2.2,"face":130}]}`. Szesc latarni na zachodzie Sienienskiego/Nowego Rynku i latarnia ze znakami (8,297) sa JUZ w silniku, nie dodawajcie ich.
- Stary eternit (falisty, szarobezowy, matowy): `"mat":"eternit"` (= `roof_eternit`) w `roofs`, `col` ok. `#6e675c`..`#8a8376`. Uzywajcie go zamiast `roof_corrugated`/`roof_metal` wszedzie, gdzie na zdjeciu jest eternit. Przyklad: `{"poly":[...],"model":"gable_u","eave":7.8,"ridge":10,"mat":"eternit","col":"#7c756a"}`.
- Azurowy plot z wachlarzami: `{"p":[..],"h":1.6,"type":"concrete_openwork","crown":"fan","col":"#bdb9ae"}` (bez `crown` = kolka).
- Daszek dwuspadowy na portalu furtki: `"portal":{"mat":"plaster","col":"#d9a066","roof":true}` albo `"roof":{"col","mat","rise","over"}`.
- Ostrzezenie o zgubionych otworach: sciana 0 patrzaca na ulice bez zadnego okna ani drzwi. Gdy sciana naprawde jest slepa, dodaj w budynku `"blank": true`.
- Drogi (w silniku, nic nie wpisujecie): zebra ze znakami przy (-221,596), zygzaki przystankowe przy (-340..-361, 700..723) i (-264..-251, 641..630).


## Dodane w rundzie 7

- **Sosna zwyczajna**: `"plants":[{"species":"scots_pine","x":..,"n":..,"h":17}]` – wysoki, goły, rdzawy pień i luźna korona wysoko (domyślnie 16 m). `"pine"` to dalej młoda, gęsta sosenka; `"pine"` z `h` ≥ 11 też daje sosnę zwyczajną. Zamiast świerków i brzóz udających sosny wpisujcie `scots_pine`.
- **Czerwona ścieżka / inny kolor płaskiej ścieżki**: `"paths":[{"p":[[x,n],...],"mat":"blocks_red","w":2.5,"col":"#.."}]` – przemalowuje istniejącą płaską nawierzchnię (ścieżka, droga, plac) wzdłuż linii; `mat` jak w `walks` (`blocks_red` = `walk_red`), `col` opcjonalny. Droga rowerowa OSM 437477096 jest już wpisana.
- **Asfalt w łatach gruntu**: `"ground":[{"mat":"asphalt","poly":[...]}]` (świeższy) albo `"asphalt_worn"` (wytarty) – ta sama tekstura co jezdnie, do miejsc, gdzie na mapie brakuje drogi.
- **Bariera drogowa (W-beam)**: `"fences":[{"type":"guardrail","p":[[x,n],...]}]` – ocynkowana falista belka na słupkach co 2 m, góra 0,75 m (`h`), końce zagięte do ziemi (`"ends":false` wyłącza), słupki co `"posts":{"every":..}`, `col` opcjonalny. Belka jest po stronie jezdni. Odcinek wchodzący na jezdnię zostanie wycięty, więc prowadź `p` poboczem.
- Wynik budowy to `game/assets/facades_area_<i>_<j>.glb` (wszystkie strefy razem, po obszarach), bez plikow per strefa.
- `ground` z pliku strefy wygrywa z domyslnym podlozem (takze z trawa z `walks`). Domyslnie przy ulicach i na zabudowanych dzialkach rosnie trawa; gola ziemie dodaje sie przez `ground` `"mat":"dirt"`. `dirt`/`sand`/`gravel` koncza sie na krawedzi jezdni (chyba ze `"over_road": true`).



## Dodane: żywopłot strzyżony, okrywa, jasny bruk, krawężnik
- `"fences":[{"type":"hedge","style":"clipped","p":[[x,n],...],"h":0.8,"w":0.7,"col":"#4f8a22"}]` – pełny, strzyżony żywopłot: prostopadłościenna bryła wzdłuż `p` z płaskim wierzchem i listkami na powierzchni, jeden ciągły odcinek, ma kolizję. `leaves` = listki na m² (90). Bez `style` żywopłot sadzi generator roślin (kępy).
- `"style":"mound"` – `p` to obrys rabaty, którą zamyka jedna masa niskich krzewów okrywowych (`h` 0.4, `col`), bez kolizji. `leaf: [szer, dł]` – rozmiar listka (półosie), `"blades": true` – pionowe źdźbła (kępa wysokiej trawy).
- `ground` `"mat":"cobble_pale"` – jasny, zaokrąglony bruk; na jezdni z mapy dodaj `"over_road": true`.
- `"structures":[{"type":"bench","x","n","face":azymut,"col":"#f2f1ec"}]` – ławka z oparciem, domyślnie biała (brązową z generatora usuń przez `clear_props`).
- `ground` `"raise": 0.1` – łata uniesiona z bocznymi ściankami (krawężnik jako wąski pas `concrete`), bez kolizji.
