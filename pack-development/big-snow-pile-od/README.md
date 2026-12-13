# Big Snow Pile OD 0.1.4 · Winter Sky

The user approved Big Snow Pile OD on December 3, 2026. `Pedal Pack/EarthQuaker Devices Palisades Preview` migrated from 0.1.3 to 0.1.4 under the Pedal Lab Factory name, retaining `eqd-palisades-circuit` and the legacy eight controls in order. The rebuilt DSP appends Boost Level, Normal / Bright, and Buffer. The Windows x64 pack requires Pedal Lab 0.84 or later.

## Calibration

The [reconstructed netlist](spice/palisades.cir.in) ran in offline ngspice 47. The 11-control implementation in [PalisadesDSP.cpp](PalisadesDSP.cpp) passed the independent HOLD set of 18 cases with 108 AC comparisons and 18 transients. Worst AC errors were 0.305 dB and 7.78°. Worst transient waveform nRMS was 5.92%. Calibration remains partial because LED and some transistor parameters are estimated and physical hardware measurements are pending. [Calibration report](spice/calibration-report.json)

On the validation machine, 48 kHz / 128-frame stereo processing took 205.8 µs median and 246.7 µs P95 over 1,200 callbacks. [Runtime measurements](spice/runtime.json)

`PalisadesDSP.dll` SHA-256 `b9f1764fe7ad8728fcc61e9f36834493bd2dedb4296c532549e39f00cbb202ca`.

## Panel

The 140 × 117.6 × 48 mm `edge=cast` enclosure uses glacier frost white powder coat, a navy Winter Sky and ice-blue panoramic snowdrifts. The panel has five knurled knobs, flanking Voice and Bandwidth rotary selectors, two miniature metal toggles, three chrome footswitches and three metal-bezel LEDs. Century Gothic Bold lettering is outlined in the SVG. All 27 labels pass the overlap check, with a minimum hardware clearance of 3.37 panel units and minimum cap height of 4.60 units.

## Installation and verification

`python pack-development/big-snow-pile-od/build_panel.py --install` exited 0. The original 0.1.3 pack was moved out of the Library scan to a local rollback directory recorded in the install log.

| Check | Exit | Result |
| --- | ---: | --- |
| `pack_tool.py validate` | 0 | Approved candidate, installed pack and export each passed seven runtime asset checks |
| Pack unit tests | 0 | 32/32 passed |
| `PedalHostCheck --panel` | 0 | Approved candidate and installed panel passed 20/50/100/200% hit checks |
| `PedalHostCheck --runtime` | 0 | Isolated pack passed model audio and the stock host state checks, which cover the nine generic controls |
| `PedalHostCheck --library` | 0 | All 53 packs passed, including legacy recovery and the multi-pedal chain |
| Byte comparison and SHA-256 | 0 | Nine files match across the candidate, installed pack and export. The nine-file legacy backup passed all eight original manifest hashes. |
| Windows Authz | 0 | Inheritance and effective read access for the current local user account verified across the Library, export, development and preview trees |

[Library pack](../../Pedal%20Pack/Big%20Snow%20Pile%20OD/) · [Standalone runtime export](../../release/Packs/Big-Snow-Pile-OD-0.1.4/) · [Before and after](../../build/previews/big-snow-pile-od/before-after.png) · [Family lineup](../../build/previews/big-snow-pile-od/family-lineup.png) · [Details](../../build/previews/big-snow-pile-od/details.png) · [Installed pedal on wood](../../build/previews/big-snow-pile-od/library-check/eqd-palisades-circuit.png) · [SHA-256](../../build/previews/big-snow-pile-od/sha256.txt) · [Install log](../../build/previews/big-snow-pile-od/install.log)
