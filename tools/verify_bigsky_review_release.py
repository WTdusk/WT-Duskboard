"""Independently verify same-version binaries, BigSky assets and manifest coverage."""
import hashlib
import json
import sys
from pathlib import Path
from release_manager import verify_release, verify_exe_version

root=Path(__file__).resolve().parents[1]
version=json.loads((root/'version.json').read_text())['version']
release=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else root/'release'/('Pedal-Lab-'+version)
verify_release(release,version)
manifest=json.loads((release/'release.json').read_text())
actual={p.relative_to(release).as_posix() for p in release.rglob('*') if p.is_file() and p.name!='release.json'}
assert actual==set(manifest['files']),'Manifest has extra/missing files'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
for source,dest in [
    ('build/PedalLab_artefacts/Release/VST3/Pedal Lab.vst3/Contents/x86_64-win/Pedal Lab.vst3',
     'VST3/Pedal Lab.vst3/Contents/x86_64-win/Pedal Lab.vst3'),
    ('build/PedalLab_artefacts/Release/Standalone/Pedal Lab.exe','Standalone/Pedal Lab.exe'),
    ('Pedal Pack/BigSky/visual/visual.json','Pedal Pack/strymon-bigsky-ir/visual/visual.json'),
    ('Pedal Pack/BigSky/visual/artwork.svg','Pedal Pack/strymon-bigsky-ir/visual/artwork.svg'),
    ('Pedal Pack/BigSky/ir/bank.json','Pedal Pack/strymon-bigsky-ir/ir/bank.json')]:
    assert sha(root/source)==sha(release/dest),dest+' is stale'
verify_exe_version(release/'Standalone/Pedal Lab.exe',version)
pack=release/'Pedal Pack/strymon-bigsky-ir'
assert len(list((pack/'ir/matrices').glob('*.wav')))==144
assert not (pack/'authoring').exists() and not list(pack.rglob('*.vst3'))
assert len(list((release/'previews/bigsky-listening').glob('*.wav')))==25
proof=json.loads((release/'checks/bigsky-review-performance.json').read_text())
assert len(proof['results'])==32 and all(r['bit_exact'] and r['allocations']==0 for r in proof['results'])
result=dict(version=version,files_verified=len(actual),matrices=144,listening_wavs=25,
            current_binary_and_visual_hashes_match=True,bit_exact_comparisons=32,sound_fidelity_approved=False)
(root/'build/bigsky-review-release-verify.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
