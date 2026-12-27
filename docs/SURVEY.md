# Instrukcja mierzacego (jedna strefa = jeden agent)
Przeczytaj w calosci docs/FACADES.md (format, pomiar, ustalenia silnika), docs/BRIEF.md, tools/sv_measure.py, tools/orto_crop.py. Obejrzyj gotowy przyklad: data/facades/pagowiec.json (dom nr 20) i data/facades/rynek_se.json.

Wlasciciel mieszka w Rakowie i jest zly, ze domy w grze nie przypominaja prawdziwych. Opisujesz PRAWDZIWE domy, plot po plocie, ze Street View.

1. Chrome: narzedzia jednym ToolSearch (tabs_context_mcp, tabs_create_mcp, navigate, computer, browser_batch, tabs_close_mcp). WLASNA karta, na koncu zamknij. Odrzuc zbedne ciasteczka, bez logowania; przy CAPTCHA przerwij i zglos.
2. Idz ulica co ~15 m, po obu stronach: widok na wprost kazdego domu, do tego skosny i zblizenie (mniejsze fov) na szczegoly. Zaslania cos? Uzyj starszej daty.
3. Najpierw popraw obrysy z ortofoto (`orto_crop.py`), usun budynki, ktorych nie ma, dodaj brakujace. Potem dopasuj kamere i mierz `View.wall` / `View.ground`. Pomiary w malych skryptach Pythona (powtarzalne).
4. Zapisuj JSON co 3-4 domy, buduj `sh tools/facades_build.sh <strefa>` i porownuj `sh tools/sv_compare.sh`. Poprawiaj wlasne warn/ERROR.
5. Kolejnosc waznosci: wlasciwy budynek, miejsce, szerokosc, okap i kalenica; ksztalt, material i kolor dachu; kolor scian (swiatlo dzienne, kilka probek); ogrodzenie i brama (typ, wysokosc, kolor, slupki); dokladna liczba, rozmiar i polozenie okien i drzwi; balkony, lukarny, kominy, schody, cokoly; slupy, krawezniki, pas trawy lub chodnik przed plotem; charakterystyczne drzewa i zywoploty.
6. Nie zmyslaj. Niewidoczne: `"src":"guess"` i spokojny wariant zgodny z ortofoto. Bez nazwisk, twarzy, tablic rejestracyjnych.
7. Budynki gospodarcze widoczne z ulicy tez opisz (prosto). Niewidocznych nie ruszaj, chyba ze ortofoto pokazuje, ze ich nie ma lub stoja zle.
8. Dlugie mury kamienne sa ciezkie; uzywaj `stone_*` tylko tam, gdzie naprawde sa.
9. Zdjecia TYLKO w /private/tmp/claude-502/s/508928195874/scratchpad/sv/<strefa>/, nigdy w projekcie. Edytujesz tylko data/facades/<strefa>.json i pliki w scratchpadzie. Nie commituj. Nie ruszaj portu 8123 ani cudzych procesow. Ciezkie rzeczy przez `tools/lock.sh gpu|blender`.
10. Kontrola koncowa: zielone obrysy na ortofoto; kazdy dom porownany ze zdjeciem obok siebie i obejrzany; bledy > 15 cm poprawione. Raport: tabela domow (numer, id, pewne/zgadniete), bledy ewidencji, czego brakuje w formacie, najslabsze porownania.
