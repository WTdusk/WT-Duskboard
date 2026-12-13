# Airflow OD 0.1.1 · Airflow v2

The user approved v2 on December 4, 2026. The original `EarthQuaker Devices Plumes (Preview)` pack moved to `Pedal Pack/Airflow OD` and was exported to `release/Packs/Airflow-OD-0.1.1`. The stable ID is `eqd-plumes-circuit`. The four-control native JSON block and the original x64 DLL are byte-identical to the legacy pack. The four TL072 stages and 16× oversampling retain the offline ngspice preview status. Pedal Lab remains at 0.84.

## Panel

The 66 × 121 × 36 mm cast enclosure uses olive-pine powder coat, scalloped knobs, a nickel LED bezel and amber-gold and moss-sage vector silkscreen. V2 adds tapered airflow ribbons and tightens the knob ticks and wordmark. The sage plate uses a uniform `(+0.42, -0.28)` registration shift. Century Gothic Bold is converted to paths at authoring time.

The MODE widget is centered at panel X = 164 and normalized Y = 0.177. The renderer centers the bushing in the left 22 units of its 50-unit widget, putting the metal center at panel X = 150. In the 840 px-wide 2× render, the measured midpoint was X = 420.0 px across rows 190–196.

## Installation and verification

From the repository root, stage with `python pack-development/airflow-od/build_panel.py`. Promote the reviewed candidate with `python pack-development/airflow-od/build_panel.py --install`. The installer creates inherited-ACL copies under the Library and release parents and moves the legacy pack to the rollback directory recorded in the install log.

| Check | Exit | Result |
| --- | ---: | --- |
| Install and export | 0 | Library pack and standalone runtime export installed |
| Pack validation | 0 | Seven runtime assets validated in both copies |
| Pack-tool tests | 0 | 32 passed |
| Installed panel | 0 | Repaint stability and 20/50/100/200% hit tests passed |
| Isolated runtime | 0 | A byte-identical export copy passed audio, panel metadata and control restore |
| Full library | 0 | 53 packs passed, plus legacy recovery and multi-pedal regression |
| SHA-256 and byte comparison | 0 | Nine files match between installed and exported packs |
| Windows ACL | 0 | All four delivery trees inherit ACLs and the current local user account can open their files |

The original, installed and exported `PlumesDSP.dll` share SHA-256 `248975877cb67562beed71ce5ad823f7feaa7f964940e4c9494250474c733734`.

[Standalone export](../../release/Packs/Airflow-OD-0.1.1/) · [Install log](../../build/previews/airflow-od/install.log) · [ACL check](../../build/previews/airflow-od/acl-check.log) · [SHA-256 manifest](../../build/previews/airflow-od/sha256.txt)

[Before and after](../../build/previews/airflow-od/before-after.png) · [Details](../../build/previews/airflow-od/details.png) · [2× wood board](../../build/previews/airflow-od/board-2x.png) · [Installed Library preview](../../build/previews/airflow-od/library-check/eqd-plumes-circuit.png)
