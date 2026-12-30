# Use a finished asset library

Some projects already have a library: a folder of GLB files with one data file that lists them. Then the
work is choosing, not modelling. This guide describes the library **Kota Indonesia** (226 assets, 222 MB):
vehicles, riders, helmets, people, street parts, shops, stalls, plants, and buildings of an Indonesian city. The files are
not part of this pack. They come with the project as `aset-glb/` and `data-aset.json`.

If the folder is missing, say so and name the step it blocks. Never guess a key: look it up in
`data-aset.json`.

## What the data file says

The field names are Indonesian, because the project is.

| Field | Meaning |
| --- | --- |
| `jenis`, `kunci`, `nama` | Kind, key, and readable name. The path is `<jenis>/<kunci>_lod0.glb`, `_lod1`, `_lod2`; a rider is one file with three levels |
| `segitiga`, `kb` | Triangles and file size, near, middle, far |
| `ukuran_plt` | Length, width, height in metres |
| `titik` | Points in metres: `jok` (seat), `gagang` (left grip), `pijakan` (left peg) |
| `ruang`, `tinggi` | Headroom above each seat, and sitting height of a seated person |
| `bagian`, `bahan` | Names of moving parts and of materials that code may change |
| `cat_contoh` | A paint colour that suits the vehicle. In the files all paint is white, also on the fire engine |
| `kelas_sikap`, `klip` | Riding class of a motorcycle, and the clips of a rider |
| `lisensi`, `sumber`, `sha256` | License, origin, and a hash per file. `library_check.py` of the verification skill compares them |
| `pakai` | Only for surroundings: `dekat` holds up from the pavement, `latar` belongs 15 metres away or more |
| `orang`, `helm_bawaan` | Man (`pria`) or woman (`wanita`), and the helmet these clothes get by default |

Units are metres, Y is up, and a vehicle faces +Z. Its origin is on the road, half way between the front
and rear wheels. A seated person has the origin at the seat, a helmet at the head.

## What is in it

| Kind | Keys |
| --- | --- |
| Motorcycles (`kendaraan`) | `skutik_2022`, `skutik_2010`, `skutik_retro`, `skutik_listrik`, `bebek_1988`, `bebek_2012`, `klasik_1978`, `sport_150`, `naked_2006`, `trail_150`, `motor_patroli`, `motor_gerobak` |
| Private cars | `hatch_2015`, `sedan_1993`, `sedan_2019`, `mpv_2008`, `mpv_2021`, `mpvlux_2020`, `suv_2022`, `crossover_2018`, `jip_1987`, `van_1994`, `van_2016`, `dkabin_2019`, `ev_2023`, `ev_suv_2024` |
| Public transport | `angkot_2004`, `taksi_2019`, `travel`, `bus_kota`, `bus_jauh`, `bus_sedang_tua`, `bajai`, `becak`, `delman` |
| Services and trucks | `polisi_sedan`, `polisi_suv`, `ambulans`, `damkar`, `truk_boks`, `truk_dump`, `truk_kayu`, `truk_tangki`, `truk_molen`, `truk_kontainer` |
| Riders (`pengendara`) | Dry: `jaket_*`, `hoodie_*`, `kaos_*`, `kemeja`, `sweter`, `wanita_*`. Rain: `jas_*`. Also `ojol`, `polisi` |
| Helmets (`helm`) | `half_*`, `half2_*`, `bogo_*`, `full_*`, `modular_*`, `trail_*`, `cetok_hitam`, `ojol`, `polisi` |
| People (`orang`) | Walking, waiting, working, `sopir_*` (drivers), `duduk_*` (passengers) |
| Street (`jalan`) | `pju_*` lamps, `lalin_*` signals, `rambu_*` signs, `zebra`, `jpo` footbridge, `halte`, barriers, `pohon_*` trees |
| Buildings (`gedung`) | `gedung_00` to `gedung_13`, `gedung_scbd` |
| Shops and houses (`lingkungan`) | `ruko`, `warung`, `minimarket`, `kedai_kopi`, `kios_kopi`, `kios_tutup`, `gerai_teh`, `lapak_pasar`, `tenda_pecel_lele`, `musala`, `spbu`, `pos_ronda`, `rumah_kampung`, `rumah_klaster`, `gerbang_klaster` |
| Carts, props, plants (`lingkungan`) | `gerobak_bakso`, `gerobak_bakso_aluminium`, `gerobak_bakso_cetak`, `tiang_listrik`, `spanduk_pecel_lele`, `gas_3kg`, `galon`, `kursi_plastik`, `bangku_plastik`, `pot_tanaman`, `pisang`, `kelapa`, `mangga`, `trembesi`, `bambu` |

## Choose by situation

| Situation | Take |
| --- | --- |
| Dry day | Jackets, hoodies, shirts. About one rider in twenty without a helmet |
| Rain | `jas_*` and `jas_ojol`, wipers on, headlamps on, wet materials |
| Morning rush | Mostly scooters and family vans, one bus, one truck at most in view |
| Two riders side by side | Different clothes, different helmet mould, different motorcycle |
| Kampung road | `warung`, `kios_tutup`, `rumah_kampung`, `pos_ronda`, `pisang`; a `tiang_listrik` every 30 metres |
| Evening pavement | `tenda_pecel_lele` with its banner, stools, `gerobak_bakso_*`; lamps on |
| Main road | `minimarket` and `spbu` 15 metres back, `ruko` in a row with other signs, `gedung_*` behind |
| Parked | The switch `parkir`: stand down, bar turned, nobody on it |
| Red light | Clip `henti` or `henti2`, brake lamp on, never the stand |

## Load it in three.js

```js
import { PustakaAset } from './muat-aset.js';
const library = await new PustakaAset('aset-glb/').buka();
const bike = await library.kendaraan('skutik_2022');
bike.cat('#0a2f6b').kondisi(0.3, 0.2).plat(5);          // paint, age, dust, number plate
const rider = await library.pengendara('jaket_denim');
await library.helm(rider, 'full_hitam');
bike.naiki(rider, 'skutik', 'henti');                   // riding class from the data file, then the state
scene.add(bike.objek);
const stall = await library.buat('lingkungan', 'warung');   // everything that is not a vehicle or a rider
stall.nyala('warung', night ? 1 : 0);                     // bulbs, neon, and light panels of shops
scene.add(stall.objek);
// every frame: rider.perbarui(seconds, distanceToCamera)
```

The class given to `naiki` must be the `kelas_sikap` of that motorcycle. With another one the hands miss
the grips; an unknown one leaves the rider in the starting pose and prints a warning.

The cables of `tiang_listrik` span 30 metres from left to right, so turn it by 90 degrees beside a road that
runs away from the camera. Things that never move still cost one draw call per material: a row of shops,
stalls, and poles took the example street from 488 to 976 calls. Merge them per material before a phone
sees them.

## Add an asset

1. Same units, axes, origin, and part names as the others. Three levels, each with its own pictures.
2. Look at it in the browser from the front and from behind, at each level, in white and in black.
3. Compare neighbouring levels at the distance where they change, by day and with lamps on: the tool
   `alat/banding-lod.mjs` of the project, or the method in [game-assets.md](game-assets.md).
4. Record origin and license in the asset register before the file enters the folder.
5. Rebuild the data file with its script. A size typed by hand is wrong after the next export.
6. Run `library_check.py check data-aset.json --assets aset-glb/`.

Where to find assets, and which sites forbid filling a library, is in `outside-assets.md` of
`realistic-3d-direction`.

## Common mistakes

| Mistake | Instead |
| --- | --- |
| A key that sounds right, such as `skutik_2020` | The list in the data file |
| Near level for all 40 vehicles | Middle and far first, near for the closest |
| Rider placed at a guessed height | Seat him with `naiki`; the clip carries the offset |
| Library copied into this skill pack | It stays with the project |
| Published without credits | Rocketbox license text and the CC BY credits ship with the game |
| Background models next to the player | Follow the column `pakai` |

**Evidence.** Run for this guide: the code above in Chrome with the real files, and 34 tests of the loader.
All 226 entries were read from the files by a script and pass `library_check.py`. NOT RUN: Unity, Unreal,
Godot, and a real phone.
