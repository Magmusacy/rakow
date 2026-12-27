# Kontrakty techniczne

## Geometria statyczna (budynki, ogrodzenia, mosty, meble uliczne)
- Blender 5.3 headless, skrypt w `blender/`. Wspólne funkcje: `blender/lib.py` (kto pierwszy, ten pisze; nie psuj sygnatur innych; własne pomocniki trzymaj u siebie).
- Materiały TYLKO po nazwie z `game/assets/tex/materials.json`, np. materiał Blendera o nazwie `plaster`. Nie osadzaj tekstur w GLB
  (`export_image_format='NONE'`). Gra podstawia wspólne materiały PBR po nazwie (nazwa do pierwszej kropki).
- UV w METRACH (1 jednostka UV = 1 m); gra dzieli przez `size` materiału. Dachy: V wzdłuż spadku.
- Kolor: atrybut koloru wierzchołków `Color` (COLOR_0, liniowy, FLOAT/BYTE CORNER) = tint; dla materiałów z `tint:false` też mnoży, więc dawaj ~biel (z lekką wariacją/zabrudzeniem). Alfa = 1.
- Dodatkowe materiały proste (bez tekstur, kolor z vertex color): `paint` (lakier/farba matowa), `metal` (metal malowany, metalness .6), `glass` (szyba okienna,
  ciemna, odbijająca), `glass_lit` (okno z ciepłym światłem w środku), `rubber`, `gold`, `emissive`.
- Okna i drzwi mają GŁĘBOKOŚĆ (wnęka 8-15 cm, rama, parapet), dachy mają okap i grubość, rynny, kominy. Krawędzie widoczne z bliska: fazki.
- Teren pod budynkiem bywa nierówny: cokół schodzi 1 m pod najniższy punkt gruntu. Wysokość gruntu: `data/build/dtm.npy`.
- Pliki GLB: współrzędne świata wpisane wprost (x, h, -n), transformacje zastosowane. Meshopt/Draco: nie używać.
- Kolizje: `data/build/colliders_<agent>.json` = lista `{"t":"poly","p":[[x,n],...],"h0":..,"h1":..}` (pionowy graniastosłup), `{"t":"seg","a":[x,n],"b":[x,n],"r":grubość/2,"h0","h1"}` lub `{"t":"cyl","c":[x,n],"r","h0","h1"}`.
- Obiekty ruchome (skrzydła bramy, drzwi, koła) = osobne węzły o znaczącej nazwie, z punktem obrotu na zawiasie/osi.

## Drzewa i rośliny
- `game/assets/veg/<gatunek>.glb`: węzły `<gatunek>_<wariant>_lod0|lod1`, pień (0,0,0), wysokość naturalna w m. Materiały `bark*` i `leaf_<atlas>`;
  atlasy liści `game/assets/veg/<atlas>_d.webp` (RGBA, alfa = maska) + `_n.webp`. Vertex color: R = AO/wnętrze korony, G = podatność na wiatr (0 pień..1 czubki), B = faza losowa liścia.

## Postacie i auto
- `game/assets/people/*.glb`: szkielet + animacje osadzone, tekstury osadzone (JPEG/WebP, max 2k), przód postaci = +Z w GLB (three.js), stopy w y=0.
- `game/assets/car.glb`: przód auta = +Z w three.js, środek między osiami na ziemi (y=0). Węzły: `body`, `glass`, `interior`, `wheel_FL|FR|RL|RR` (oś w środku koła), `door_FL` (zawias), `steering_wheel`,
  `lights_head`, `lights_tail`, `lights_brake`, `lights_reverse`, `blinker_L|R`, `plate`.
  Materiały: `car_paint`, `car_glass`, `car_chrome`, `car_black`, `car_rubber`, `car_rim`, `car_interior`, `car_headlight`, `car_taillight`...

## Dane świata: `game/world/*` (JSON/bin), opis w `game/world/README.md` (agent terenu)

## Format `game/world/` (agent terenu = T, roślin/ogrodzeń/rekwizytów = V)
Wszystkie rastry: wiersz 0 = PÓŁNOC (n=+900, z=-900), kolumna 0 = ZACHÓD (x=-900).
- T `height.bin` Uint16LE 1801x1801, węzły co 1 m (x=-900+c, z=-900+r), `h = v/1000 - 10`. Po korekcie pod drogi (teren 10 cm pod wnętrzem jezdni, łagodne pobocza) i koryto rzeki.
- T `far.bin` Uint16LE 801x801 co 10 m, zasięg ±4000, `h = v/100 - 100`.
- T `splat0.png`, `splat1.png`, `splat2.png` RGB 3600x3600 (0.5 m/px), wagi 0..255, miękkie krawędzie. Baza (gdy suma=0) = bujna trawa `g_grass`.
  splat0: R=`g_dirt`, G=`g_track` (ubity szuter), B=`g_sand`; splat1: R=`g_forest`, G=`g_field`, B=`g_grass_dry`; splat2: R=`g_gravel`, G=mokro/muł `g_mud`, B=gęstość źdźbeł trawy 3D (0 na drogach, w budynkach, na polu; 128 trawnik skoszony; 255 wysoka łąka).
- T `orto.jpg` 2048x2048 (-900..900): kolor makro bez cieni i dachów/koron (inpainting), rozmyty ~1.5 m; `orto_far.jpg` 2048 (±4000).
- T `roads.glb`: siatki nawierzchni leżące ~3 cm nad gruntem, materiały z biblioteki (`asphalt`,`asphalt_worn`,`concrete_ground`,`sett`,`paving`,`paving_slabs`,`cobble`,`g_track`), UV w metrach wzdłuż osi, COLOR_0: rgb = tint (łaty, zabrudzenia, koleiny), A = miękka krawędź; krawężniki `concrete`; oznakowanie poziome osobnym materiałem `roadpaint`.
- T `water.glb`: powierzchnia Czarnej, stawów, rozlewisk; UV.x w poprzek 0..1, UV.y w metrach z prądem; COLOR_0.r = głębokość/2 m, g = prędkość nurtu, b = odległość od brzegu/5 m.
- T `surface.png` L 1800x1800 (1 m): 0 trawa, 1 asfalt, 2 kostka/bruk, 3 szuter/droga gruntowa, 4 las, 5 pole, 6 woda, 7 beton/płyty, 8 piach, 9 mokradło.
- T `map.json`: osie dróg `{name, kind, w, p:[[x,n,h]..]}`, rzeka, obrysy budynków (do minimapy i ruchu), punkty POI `{name,x,n}`.
- V `veg.json` + `veg.bin`: lista gatunków z offsetami; rekord Float32 x5: x, n, h, skala, obrót. `fences.glb`, `props.glb` (instancje prostych rekwizytów scalone), `wires.json` (słupy i przewody).
- Budynki: `game/assets/village_<i>_<j>.glb` (kafel 300 m), `landmarks.glb`, `podole10.glb`, `podole10_gate.glb`.
- Kolizje wszystkich agentów scala koordynator do `game/world/colliders.json`.

## Moduły gry (three.js, `import * as THREE from 'three/webgpu'`)
`main.js` (koordynator) tworzy `world = { scene, camera, renderer, heightAt(x,z), normalAt(x,z,out), surfaceAt(x,z)->id, waterAt(x,z)->{h,depth}|null, colliders, gates, map }`.
`game/js/gameplay/` (agent G): `physics.js`, `player.js`, `car.js`, `camera.js`, `input.js`, `collide.js`.
