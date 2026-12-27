// Co wczytuje się dopiero po starcie gry (w tle, od najbliższych). Tej samej listy używa tools/build.mjs,
// żeby pliki potrzebne na starcie leżały razem na początku paczek.
// Na starcie zostają: Podole 10, rynek (facades_area_2_2), bryły domów całej wsi (village_*), drogi, Dino.
export const LATER = ['facades_area_2_3', 'facades_area_2_1', 'facades_area_1_1', 'facades_area_1_2', 'facades_area_3_2', 'facades_area_1_3', 'facades_area_3_3', 'facades_area_3_1', 'facades_area_0_3', 'facades_area_1_4', 'facades_area_4_3', 'facades_area_3_4', 'facades_area_0_4', 'facades_area_4_4'];
export const later = file => { const k = LATER.indexOf(file.split('/').pop().replace('.glb', '')); return k < 0 ? (/assets\/(voice|audio)\/.*(?<!\.json)$/.test(file) ? 99 : -1) : k; };
