"""Freeze the measured BigSky bank into a source-free acceptance candidate.

No sound fitting or tail extension is performed here. Source snapshots and
the supplied VST stay in the authoring workspace. Listening signals are new
deterministic synthetic plucks, not recordings of a real guitar.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import numpy as np
from analyse_bigsky_ir import read_wav


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def wav(path, audio):
    data=np.asarray(audio,dtype='<f4').tobytes()
    fmt=struct.pack('<HHIIHH',3,2,48000,384000,8,32)
    payload=b'WAVEfmt '+struct.pack('<I',16)+fmt+b'data'+struct.pack('<I',len(data))+data
    path.write_bytes(b'RIFF'+struct.pack('<I',len(payload))+payload)


def freeze(project):
    target=project/'Pedal Pack/BigSky'
    if (target/'pack.json').exists() or (target/'ir/bank.json').exists():
        raise ValueError('Candidate already exists; do not overwrite a frozen bank')
    original=json.loads((project/'build/bigsky-bank.calibrated-mod-experiment.json').read_text())
    fixture=json.loads((project/'build/bigsky-ui-fixture/pack.json').read_text())
    fixture.update(id='strymon-bigsky-ir', name='BigSky IR Hybrid (Preview)',
                   pack_version='0.1.0', description='Runtime Notes.txt',
                   asset_rights='Private acceptance candidate derived from user-supplied BigSky VST; source plugin excluded.')
    defaults=original['types'][8]['defaults']
    values=dict(gain=defaults[0],aux1=defaults[1],tone=defaults[2],aux2=defaults[3],mix=30,ir_type=8)
    for c in fixture['ir']['controls']: c['default']=values[c['id']]
    bank={k:original[k] for k in ['version','sample_rate','matrix_channels','fidelity']}
    bank['types']=[]
    for typ in original['types']:
        bank['types'].append({k:v for k,v in typ.items() if k!='source_parameter_indices'})
    bank['states']=[]
    (target/'ir/matrices').mkdir(parents=True,exist_ok=True)
    for state in original['states']:
        source=project/'build'/state['file']
        if hashlib.sha256(source.read_bytes()).hexdigest()!=state['sha256']:
            raise ValueError('Captured matrix changed: '+str(source))
        relative='ir/matrices/'+source.name
        destination=target/relative
        if destination.exists(): raise ValueError('Matrix already exists: '+relative)
        shutil.copy2(source,destination)
        bank['states'].append({**{k:state[k] for k in ['type','d','t','s','samples','sha256','tail_converged']},'file':relative})
    bank['limitations']=original['limitations']
    write_json(target/'ir/bank.json',bank)
    (target/'Runtime Notes.txt').write_text(
        'BigSky IR Hybrid — 试听验收候选\n'
        '12 类型；144 份 48 kHz 四通道矩阵。通用旋钮连续插值；专有参数固定原插件默认。\n'
        '初始为 Hall，Mix 30%；类型切换保留通用旋钮当前位置，不分别恢复每类默认。\n'
        'Magneto / Nonlinear 的 PRE-DELAY 为原通用 Feedback；部分类型的 Decay / Tone 对应 Time、Room Size、Damping。\n'
        '类型需后台加载；加载中继续旧类型，成功后切入，旧类型尾音不跨类型保留。Lite / Full 使用同一 IR。\n'
        '动态与调制为近似：Chorale、Shimmer、Swell、部分 Mod 与原插件存在差异；Swell 弱尾未完整识别。\n'
        '独立拨弦材料中 Chorale 总能量高约 6.28 dB，尚未通过音色还原验收；详见 0.70 说明。\n'
        'Cloud 最大 Decay、Magneto 高反馈、Nonlinear 最大 Time/反馈存在有限长度尾音；不等同无限持续反馈。\n'
        '仅用于本轮试听验收；尚未完成音色与真机外观验收。建议先以单实例、48 kHz、512 或 1024 缓冲试听，再按实际宿主调整。\n',encoding='utf-8')
    # Manifest is the final commit point; incomplete copies stay undiscoverable.
    write_json(target/'pack.json',fixture)
    print('Frozen candidate:',target,'matrices=',len(bank['states']))


def signals(project,root):
    if root.exists(): raise ValueError('Choose a new listening directory')
    root.mkdir(parents=True)
    bank=json.loads((project/'Pedal Pack/BigSky/ir/bank.json').read_text())
    x=np.zeros((48000*36,2),dtype=np.float64)
    rng=np.random.default_rng(20261115)
    # Unequal stereo notes, mono chords, short retriggers and a longer chord.
    events=[(0.,[146.832,220.,293.665],2.8,0.),(3.8,[196.,246.942,329.628],2.4,.25),
            (7.1,[164.814],.16,-.4),(7.5,[185.],.18,.4),(8.,[220.],.3,0.),
            (9.6,[130.813,196.,261.626,329.628],4.,-.15)]
    for start,frequencies,duration,pan in events:
        t=np.arange(round(duration*48000))/48000
        tone=np.zeros(len(t))
        for frequency in frequencies:
            for h in range(1,9):
                tone+=np.sin(2*np.pi*frequency*h*t+rng.uniform(-.08,.08))*np.exp(-t*(1.3+h*.18))/h**1.4
        tone*=np.minimum(1,t/.002)*np.minimum(1,(duration-t)/.015)
        offset=round(start*48000)
        x[offset:offset+len(t),0]+=tone*(1-pan)
        x[offset:offset+len(t),1]+=tone*(1+pan)
    x*=.16/np.max(np.abs(x))
    wav(root/'input.wav',x);np.asarray(x,dtype='<f4').tofile(root/'input.f32')
    jobs=[]
    for typ in bank['types']:
        d,s,t,m=typ['defaults']
        jobs.append(dict(id=f"{typ['index']:02d}_{typ['name']}",type=typ['index'],decay=d,secondary=s,tone=t,mod=m))
    write_json(root/'source-jobs.json',dict(input='input.wav',output='source',purpose='Frozen candidate independent synthetic-pluck listening comparison; no fitting',jobs=jobs))
    write_json(root/'engine-jobs.json',dict(jobs=jobs))
    print('Listening input:',root)


def listening(root):
    jobs=json.loads((root/'engine-jobs.json').read_text())['jobs']
    out=root/'listen';out.mkdir(exist_ok=False)
    shutil.copy2(root/'input.wav',out/'00_Dry_Input.wav')
    report=[]
    for job in jobs:
        name=job['id'];rate,source=read_wav(root/'source'/(name+'.wav'))
        engine=np.fromfile(root/'engine'/(name+'.f32'),dtype='<f4').reshape(-1,2)
        if rate!=48000 or source.shape!=engine.shape or not np.all(np.isfinite(engine)): raise ValueError('Invalid listening pair')
        # One shared gain for the pair. No independent loudness normalization.
        peak=max(np.max(np.abs(source)),np.max(np.abs(engine)))
        gain=min(1.,.94/max(peak,1.e-12))
        wav(out/(name+'_A_Source.wav'),source*gain)
        wav(out/(name+'_B_IR_Hybrid.wav'),engine*gain)
        error=10*np.log10(np.sum(engine.astype(float)**2)/max(np.sum(source.astype(float)**2),1.e-30))
        report.append(dict(type=job['type'],name=name,energy_error_db=float(error),shared_pair_gain=float(gain),source_peak=float(np.max(np.abs(source))),engine_peak=float(np.max(np.abs(engine)))))
    write_json(root/'listening-report.json',dict(note='Independent synthetic plucks; energy is diagnostic, not perceptual similarity. Identical gain applied within each pair.',types=report))
    (out/'试听说明.txt').write_text('每类 A 是原插件，B 是本次 IR Hybrid。全湿、相同通用旋钮值，专有参数默认。\n同一对只施加相同防削波增益，未分别匹配响度。输入为新合成拨弦素材，并非真实吉他录音。\n两份文件从同一时间起点播放；建议比较空间、起音、音高变化、调制和尾音。\n',encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['freeze','signals','listening'])
    p.add_argument('--root',type=Path,default=Path('build/bigsky-acceptance-listening'))
    args=p.parse_args();project=Path(__file__).resolve().parents[1]
    if args.command=='freeze': freeze(project)
    elif args.command=='signals': signals(project,args.root)
    else: listening(args.root)
