"""Rynek: pozycje odczytane z ortofotomapy, wspolne dla place_veg i place_props."""
# male kuliste drzewa w kwadratowych donicach na chodnikach (pd-zach., pd-wsch., pn-zach., pn-wsch.)
MARKET_TREES = [(5.6, 148.0), (15.0, 141.0), (24.0, 133.5), (33.5, 125.6), (43.0, 118.0), (52.5, 110.6), (62.5, 103.0),
                (107.0, 126.0), (97.5, 116.0), (90.0, 109.0), (81.0, 100.0),
                (2.5, 201.0), (8.0, 211.0), (15.0, 222.0), (22.0, 233.0),
                (86.0, 222.0), (93.0, 216.0), (114.0, 192.5), (123.0, 185.0), (132.0, 176.0)]
# wyspa drzew na poludniowej czesci placu (obrys korony z ortofotomapy)
ISLAND = [(42, 155), (48, 160), (60, 158), (80, 160), (100, 157), (112, 151), (104, 143), (92, 133), (80, 121), (70, 118),
          (58, 121), (45, 128), (40, 140)]
# nos wyspy obwiedziony lukiem slupkow (poza slupkami z landmarks_rynek)
NOSE = [[(113.6, 150.2), (110.0, 146.6), (106.0, 143.2), (101.5, 139.2), (97.0, 135.0)]]
