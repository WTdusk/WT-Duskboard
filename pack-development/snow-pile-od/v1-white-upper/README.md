# Snow Pile OD 0.1.1

Staged on December 2, 2026 for visual review. The source Library pack is `Pedal Pack/EarthQuaker Devices Dunes (Preview)`. The candidate retains the ID `eqd-dunes-circuit`, the six-control `native` block byte for byte, and the original Windows x64 DSP. The offline ngspice calibration remains partial and uses estimated devices and fixed source/load conditions. Plugin version `0.84` and the eight legacy files match their pre-stage hashes.

## Panel

The 66 × 121 × 36 mm cast enclosure uses a 300 × 550 panel canvas, 5 mm corners with 16 segments per corner, Glacier Frost White powder coat, and three slate-navy knurled knobs. The original snowdrift artwork uses flat Deep Alpine Navy and Glacial Ice Blue, with a single `(+0.45, +0.35)` canvas-unit registration offset on the ice-blue plate. The nickel LED bezel lives in its own hardware overlay. Century Gothic Bold is a local authoring input. The SVG contains outlined glyphs, and the runtime pack contains no font file.

Five overlapping snowbanks use the exposed powder coat for the lit upper-left faces. Ice-blue leeward slopes, navy crest lines, three snow stars, and two snow dots fill the lower panel around the LED and footswitch.

| Hardware | Recipe X, Y | Nominal face X, Y in units | Recipe size |
| --- | --- | --- | --- |
| Tone | 0.215, 0.165 | 64.5, 90.75 | 0.260 |
| Gain | 0.785, 0.165 | 235.5, 90.75 | 0.260 |
| Volume | 0.50, 0.355 | 150, 195.25 | 0.265 |
| Voice `toggle3` | 0.57, 0.165 | 171, 90.75 | 76/300 |
| Normal/Bright `toggle` | 0.21, 0.405 | 63, 222.75 | 34/300 |
| Bandwidth `toggle` | 0.79, 0.405 | 237, 222.75 | 34/300 |
| LED bezel | 0.50, 0.615 | 150, 338.25 | 8.85 u outer radius |
| Footswitch | 0.50, 0.765 | 150, 420.75 | 14.2 mm |

The Voice combo box is 76 × 56 units with its center at `(171, 91)`. The renderer draws the lever in its left `floor(76 × 0.45) = 34` units. The visible center is `(171 − 38 + 17, 91) = (150, 91)`. Gain's 109-unit hitbox starts at x = 181, leaving 10 canvas units between its edge and the Voice hitbox center. The two direct toggles use 34 × 34 bounds centered at `(63, 222)` and `(237, 222)` after integer layout. All three nuts measure 21.76 units (4.7872 mm) across their vertices. Each lever tip measures 5.2224 × 5.6576 units.

The builder checks the actual outlined text bounds against the hardware and shadow footprints. Printed cap heights span 8.5–23 units. The smallest calculated text clearance is 2.76 units.

## Local commands

Run from the repository root using Windows, Python with Pillow and fontTools, the local `GOTHICB.TTF`, and the existing Release HostCheck.

```powershell
python pack-development/snow-pile-od/build_panel.py
python tools/pack_tool.py validate build/previews/snow-pile-od/candidate
python -m unittest discover -s tools -p test_pack_tool.py
```

| Check | Exit | Result |
| --- | ---: | --- |
| Artwork and bezel SVG generation | 0 | Two flat ink colors in the panel artwork |
| `PedalHostCheck --panel` on legacy | 0 | 20/50/100/200% hits passed |
| `PedalHostCheck --panel` on staged candidate | 0 | 20/50/100/200% hits passed |
| Stage script | 0 | Updated candidate, thumbnail, checksums, and previews |
| Staged `pack_tool.py validate` | 0 | Seven runtime assets passed with the expected prototype note |
| Pack tool unit tests | 0 | 32 passed |
| Integrity check | 0 | All staged checksums matched, and legacy pack and plugin-version hashes matched their originals |

The HostCheck hit-test block matches the pre-edit source excerpt. The working file and the existing executable both match their SHA-256 hashes from the start of this revision. The untracked C++ file has no committed baseline for a whole-file historical comparison.

The source and candidate `runtime/windows-x64/DunesDSP.dll` are byte-identical. SHA-256 `12c8ad083d4a9bfc5c73aafcda4cd3e575dc236fc7a7f62e4f96fe63aff62dad`.

## Review and install

- [Before and after on wood](../../build/previews/snow-pile-od/before-after.png)
- [Three native 2× details](../../build/previews/snow-pile-od/details.png)
- [Staged candidate](../../build/previews/snow-pile-od/candidate)
- [Legacy host snapshots](../../build/previews/snow-pile-od/before) and [candidate host snapshots](../../build/previews/snow-pile-od/after)
- [Staging log](../../build/previews/snow-pile-od/stage.log)

After visual approval, the install command below promotes the staged candidate to `Pedal Pack/Snow Pile OD` and exports `release/Packs/Snow-Pile-OD-0.1.1`. It preflights the candidate before modifying the Library, verifies both copies, runs the isolated and Library host checks, and retains the legacy pack as a local rollback copy. This command is pending.

```powershell
python pack-development/snow-pile-od/build_panel.py --install
```
