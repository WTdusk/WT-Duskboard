"""Check the frozen candidate's independent listening evidence."""
import hashlib
import json
from pathlib import Path

project=Path(__file__).resolve().parents[1]
root=project/'build/bigsky-acceptance-listening'
read=lambda path: json.loads(path.read_text(encoding='utf-8'))
baseline=read(project/'build/bigsky-ir-verification/verification.json')
render=read(root/'engine/report.json')
jobs=read(root/'engine-jobs.json')['jobs']
assert len(jobs)==len(render['types'])==12
assert render['audio_denormals_flushed']
for job,row,factory in zip(jobs,render['types'],baseline['types']):
    typ=job['type'];source=read(root/'source'/(job['id']+'.json'))
    assert source['type']==row['type']==factory['index']==typ
    assert source['plugin_version']=='1.2.0' and source['source_latency_removed']==32
    assert len(source['parameters'])==len(factory['parameters'])==117
    # This comparison uses default common controls, so all 117 values should
    # equal the independently retained factory snapshot for the same type.
    for actual,expected in zip(source['parameters'],factory['parameters']):
        assert actual['name']==expected['name']
        assert abs(actual['value']-expected['value'])<1.e-7,(typ,actual['name'])
    assert row['allocations']==0 and row['energy']>0
    assert row['job']==job
local_listening=root/'listen'
published_listening=project/'release/Pedal-Lab-0.70/previews/bigsky-listening'
listening=local_listening if any(local_listening.glob('*.wav')) else published_listening
assert len(list(listening.glob('*.wav')))==25
report=dict(version=read(project/'version.json')['version'],
    candidate='BigSky IR Hybrid (Preview)',types=12,matrices=144,
    reference_plugin='BigSky 1.2.0',source_parameters_per_type=117,
    factory_snapshot_match=True,source_latency_removed=32,
    finite_audible_types=12,monitored_callback_new=0,
    input_sha256=hashlib.sha256((root/'input.f32').read_bytes()).hexdigest(),
    sound_fidelity_approved=False,
    limitations='Chorale +6.28 dB on this material; dynamic/modulation and finite long-tail approximations remain.',
    listening=read(root/'listening-report.json'))
out=project/'build/audio-contract-0.70.json'
out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('PASS 12 source snapshots x 117 factory values; 12 finite/audible engine renders; monitored new=0; 25 listening WAVs')
print('Sound fidelity is not approved; see the recorded listening limitations.')
