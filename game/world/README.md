# game/world: pliki terenu i dróg (agent T)

Układ: x = E−644200, n = N−313800, h = H−220 (EPSG:2180). W three.js X = x, Y = h, Z = −n.
Rastry: wiersz 0 to północ, kolumna 0 to zachód.

## Budowanie

    .venv/bin/python tools/world_build.py       # teren, drogi, woda, grunt (ok. 25–60 s)
    .venv/bin/python tools/world_verify.py      # kontrola liczbowa
    .venv/bin/python tools/world_preview.py out.jpg x n half   # siatki na ortofotomapie
    .venv/bin/python tools/world_render.py [widok]             # podgląd Blender -> docs/ref/render_terrain_*.jpg

Wejścia: `data/build/dtm.npy`, `dtm_far.npy`, `route_podole.json`, `egib_buildings.geojson`,
`data/raw/osm.json`, ortofotomapa i granice działek (`tools/world_parcels.py`, pobiera je przy pierwszym
budowaniu z WFS EGiB do `data/build/world_cache/parcels_all.json`). `tools/world_lock_podole.npz` zamraża wysokości w oknie
x −45..60, n −85..45, bo budynki Podole 10 są do nich dopasowane. Zmiana terenu w tym oknie wymaga
świadomego odtworzenia tego pliku i ponownego dopasowania budynków.

## Pliki

| plik | format |
|---|---|
| height.bin | Uint16LE 1801², węzły co 1 m, h = v/1000 − 10 |
| far.bin | Uint16LE 801², co 10 m, ±4000 m, h = v/100 − 100 |
| splat0.png | 3600² (0,5 m/px): R ziemia, G ubity szuter, B piasek |
| splat1.png | R ściółka leśna, G pole, B sucha trawa |
| splat2.png | R żwir, G muł, B wysokość trawy 3D (255 = 1,0) |
| surface.png | L 1800²: 0 trawa, 1 asfalt, 2 kostka, 3 żwir/ziemia, 4 las, 5 pole, 6 woda, 7 beton, 8 piasek, 9 mokradło |
| orto.jpg, orto_far.jpg | 2048², kolor makro bez cieni drzew i budynków |
| roads.glb | nawierzchnie, krawężniki (`concrete`), oznakowanie (`roadpaint`), COLOR_0 z alfą na brzegach |
| water.glb | lustro wody; kolor wierzchołków: r = głębokość/2, g = prąd, b = odległość od brzegu/5 |
| map.json | patrz niżej |

## map.json

- `roads[]`: `{name, kind, hw, w, ref, oneway, bridge, p: [[x,n,h]]}`
- `rivers[]`: `{kind, w, p: [[x,n,poziom]]}`; `water[]`: poligony `[[x,n]]`
- `buildings[]`: obrysy `[[x,n]]` z EGiB
- `decks[]`: `{name, poly, profile: [[x,n,h]], width, road_w, sidewalk: [lewy,prawy], sidewalk_h, thickness, ground}`.
  `h` to góra jezdni; chodnik leży o `sidewalk_h` wyżej. Nawierzchnia pomostu jest w roads.glb, więc góra
  modelu mostu powinna być co najmniej 2 cm poniżej `h`. Fizyka musi brać wysokość z `decks`, bo
  height.bin pod mostem to dno doliny.
- `poi[]`, `roundabouts[]`, `fountain`, `spawn: {x, n, heading_to}`

## Zależności wysokościowe

- Teren leży zwykle ok. 5 cm pod jezdnią (kontrakt mówi o 10 cm dla jezdni).
- Chodniki i plac są podniesione o 11 cm (Rynek 6 cm).
- Podole: fugi, łata, włazy, krawężnik (6 cm), kostka i koleiny od podwórka na wał (od n −21,5) są w roads.glb.
  Od bramy do n −22 koleiny rysuje siatka podjazdu z modelu Podole 10, pod nią jest splat.
- game/js/terrain.js wyostrza granice warstw splat w oknie Podole (x −45..60, z −45..85).
- Ślepe końce asfaltu i betonu przy drogach gruntowych są przycięte do ich krawędzi (V.TRIMS),
  z nawianym żwirem i okruchami. Rów przy moście na Kościelnej (OSM 1122949383) jest suchy i trawiasty.

Normalne w roads.glb i water.glb są w int8 (KHR_mesh_quantization, obsługuje go GLTFLoader).

## Brzegi i woda
- Teren przy wodzie (ok. ±3 m od linii brzegu, zmiana najwyżej ±0,85 m) przechodzi liniowo przez poziom lustra, więc linia wody jest gładka mimo siatki 1 m (`world_terrain.shape_banks`). W splatach: pod wodą `mud`, na brzegu pas błota z ciemną ziemią.
- `water.glb` COLOR_0: r = głębokość/2 m, g = nurt (0,55 cieki, 0,08 stawy), b = odległość od linii wody/5 m (0 na brzegu i poza nim). Pas brzegowy ma siatkę ok. 1 m, środek 2 m.
- `uv.y` = metry wzdłuż cieku, rosną z prądem i są ciągłe między odcinkami (Czarna od ok. 1057 do 3646; dopływy kończą się wartością z ujścia). `uv.x` = strona koryta.
