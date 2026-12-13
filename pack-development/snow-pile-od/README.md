# Snow Pile OD 0.1.1 · Winter Sky Upper (v2)

The user approved Winter Sky Upper v2 on December 2, 2026. The original `Pedal Pack/EarthQuaker Devices Dunes (Preview)` moved to `Pedal Pack/Snow Pile OD`, with a standalone export at `release/Packs/Snow-Pile-OD-0.1.1`. The pack retains the ID `eqd-dunes-circuit`, the six-control `native` block byte for byte, and the original Windows x64 DSP. The offline ngspice calibration remains partial and uses estimated devices and fixed source/load conditions. The plugin version is `0.84`.

## Panel

The 66 × 121 × 36 mm cast enclosure uses a 300 × 550 panel canvas, 5 mm corners with 16 segments per corner, and Glacier Frost White powder coat. The flat Deep Alpine Navy upper field has a 15-unit top and side inset and 10-unit rounded top corners. The two rear snowbanks form its curved lower edge. Frost-white knurled grips, ice-silver caps, navy pointers and snow-white outlined labels contrast with the field. Four small snow stars and three snow dots sit below the controls.

The five overlapping snowbanks use the exposed powder coat for the lit faces and Glacial Ice Blue for the slopes. All ice-blue artwork shares a `(+0.45, +0.35)` canvas-unit registration offset. The nickel LED bezel moved up 5.5 canvas units and sits in the navy saddle between the rear crests. The footswitch and two-line wordmark sit on the Glacier Frost White base. Century Gothic Bold is a local authoring input, and the SVG carries the glyphs as paths.

| Hardware | Recipe X, Y | Nominal face X, Y in units | Recipe size |
| --- | --- | --- | --- |
| Tone | 0.215, 0.165 | 64.5, 90.75 | 0.260 |
| Gain | 0.785, 0.165 | 235.5, 90.75 | 0.260 |
| Volume | 0.50, 0.355 | 150, 195.25 | 0.265 |
| Voice `toggle3` | 0.57, 0.165 | 171, 90.75 | 76/300 |
| Normal/Bright `toggle` | 0.21, 0.405 | 63, 222.75 | 34/300 |
| Bandwidth `toggle` | 0.79, 0.405 | 237, 222.75 | 34/300 |
| LED bezel | 0.50, 0.605 | 150, 332.75 | 8.85 u outer radius |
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
| Artwork and bezel SVG generation | 0 | Flat navy, ice blue and snow white in the panel artwork, with a separate bezel overlay |
| `PedalHostCheck --panel` on legacy | 0 | 20/50/100/200% hits passed |
| `PedalHostCheck --panel` on staged candidate | 0 | 20/50/100/200% hits passed |
| Stage script | 0 | Updated candidate, thumbnail, checksums and previews, including the three-way comparison |
| Staged `pack_tool.py validate` | 0 | Seven runtime assets passed with the expected prototype note |
| Pack tool unit tests | 0 | 32 passed |
| Integrity check | 0 | v1 and v2 `pack.json`, DSP, and all six control geometries match. Candidate, archive and legacy checksums passed. |

The existing HostCheck source and executable match their start-of-revision SHA-256 hashes.

The source and candidate `runtime/windows-x64/DunesDSP.dll` are byte-identical. SHA-256 `12c8ad083d4a9bfc5c73aafcda4cd3e575dc236fc7a7f62e4f96fe63aff62dad`.

## Previews

- [Legacy Dunes / v1 White Upper / v2 Winter Sky Upper on wood](../../build/previews/snow-pile-od/v1-vs-v2.png)
- [Before and after on wood](../../build/previews/snow-pile-od/before-after.png)
- [Three native 2× details](../../build/previews/snow-pile-od/details.png)
- [Staged candidate](../../build/previews/snow-pile-od/candidate)
- [Legacy host snapshots](../../build/previews/snow-pile-od/before) and [candidate host snapshots](../../build/previews/snow-pile-od/after)
- [Staging log](../../build/previews/snow-pile-od/stage.log)

## v1 archive and rollback

The v1 authoring set, two original previews and nine candidate files were copied byte for byte before the v2 edits. All 15 files match their pre-install SHA-256 hashes. The v2 comparison uses the archived v1 HostCheck thumbnail. The archived v1 candidate is available for visual reference and local rollback. [v1 authoring archive](v1-white-upper/) · [v1 preview and candidate archive](../../build/previews/snow-pile-od/v1-white-upper/)

## Installation

The install command promoted the approved candidate and exported the independent runtime pack. The legacy pack has a local rollback copy at the path recorded in the install log.

```powershell
python pack-development/snow-pile-od/build_panel.py --install
```

| Final verification | Exit | Result |
| --- | ---: | --- |
| `build_panel.py --install` | 0 | Library migration and release export completed |
| `pack_tool.py validate` | 0 | Installed pack and release export each passed all seven runtime asset checks |
| `python -m unittest discover -s tools -p test_pack_tool.py` | 0 | All 32 tests passed |
| `PedalHostCheck --panel` | 0 | Installed panel passed 20/50/100/200% hit tests |
| `PedalHostCheck --runtime` | 0 | An isolated copy of the release export passed model audio, visual metadata and independent control restore checks |
| `PedalHostCheck --library` | 0 | 53 packs passed, including legacy recovery, rapid-request cancellation and the multi-pedal chain |
| SHA-256 and byte comparison | 0 | Nine files match across the installed and released packs, including the pinned DSP hash above |
| Windows ACL | 0 | Inheritance enabled throughout the four delivery directories, with effective read access for the current local user account verified by Windows Authz |

[Installed Library pack](../../Pedal%20Pack/Snow%20Pile%20OD/) · [Standalone runtime export](../../release/Packs/Snow-Pile-OD-0.1.1/) · [SHA-256 manifest](../../build/previews/snow-pile-od/sha256.txt) · [Installed pedal on wood](../../build/previews/snow-pile-od/library-check/eqd-dunes-circuit.png) · [Install and regression log](../../build/previews/snow-pile-od/install.log)
