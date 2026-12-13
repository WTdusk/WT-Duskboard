"""IR format tests use tiny generated matrices; never require BigSky or its licence."""
import json
import struct
import unittest
from test_pack_tool import PackFormatTests
from pack_tool import validate, package


class IRPackTests(PackFormatTests):
    def setUp(self):
        super().setUp()
        self.manifest=json.loads((self.root/'pack.json').read_text(encoding='utf-8'))
        controls=self.manifest.pop('parametric')['controls']
        controls=[c for c in controls if c['id'] in {'gain','tone','aux1'}]
        controls += [dict(id='ir_type',name='Type',type='switch',choices=[f'Type {i}' for i in range(12)],default=8),
                     dict(id='mix',name='Mix',type='knob',min=0,max=100,default=30)]
        self.manifest['ir']=dict(version=1,sample_rate=48000,bank='ir/bank.json',controls=controls)
        (self.root/'pack.json').write_text(json.dumps(self.manifest),encoding='utf-8')
        (self.root/'ir').mkdir()
        self.bank=dict(version=1,sample_rate=48000,matrix_channels='LL,RL,LR,RR',types=[],states=[])
        for i in range(12):
            self.bank['types'].append(dict(index=i,decay=[0,1],tone=[0,1],secondary=[0],secondary_mode='predelay'))
            for d in range(2):
                for t in range(2): self.bank['states'].append(dict(type=i,d=d,t=t,s=0,file='ir/matrix.wav',samples=64))
        self.save_bank()
        audio=struct.pack('<256f',*([.1,.02,.03,.08]+[0.]*252))
        fmt=struct.pack('<HHIIHH',3,4,48000,48000*16,16,32)
        payload=b'WAVEfmt '+struct.pack('<I',16)+fmt+b'data'+struct.pack('<I',len(audio))+audio
        (self.root/'ir/matrix.wav').write_bytes(b'RIFF'+struct.pack('<I',len(payload))+payload)
    def save_bank(self):
        (self.root/'ir/bank.json').write_text(json.dumps(self.bank),encoding='utf-8')
    def test_ir_export_excludes_source_plugin(self):
        (self.root/'BigSky.vst3').write_bytes(b'private capture source')
        output=self.root.parent/'runtime-ir'
        package(self.root,output)
        self.assertFalse((output/'BigSky.vst3').exists())
        self.assertEqual(len(list(output.rglob('*.nam'))),0)
        self.assertEqual(len(list(output.rglob('*.wav'))),1)
        validate(output)
    def test_all_twelve_types_required(self):
        self.bank['types'].pop();self.save_bank()
        with self.assertRaises(ValueError): validate(self.root)
    def test_grid_hole_rejected(self):
        self.bank['states'].pop(3);self.save_bank()
        with self.assertRaises(ValueError): validate(self.root)
    def test_grid_reorder_rejected(self):
        self.bank['states'][0],self.bank['states'][1]=self.bank['states'][1],self.bank['states'][0];self.save_bank()
        with self.assertRaises(ValueError): validate(self.root)
    def test_matrix_length_checked(self):
        self.bank['states'][0]['samples']=63;self.save_bank()
        with self.assertRaises(ValueError): validate(self.root)
    def test_missing_matrix_rejected(self):
        (self.root/'ir/matrix.wav').unlink()
        with self.assertRaises(ValueError): validate(self.root)
    def test_nonfinite_matrix_rejected(self):
        path=self.root/'ir/matrix.wav';raw=bytearray(path.read_bytes());struct.pack_into('<f',raw,44,float('nan'));path.write_bytes(raw)
        with self.assertRaises(ValueError): validate(self.root)
    def test_legacy_mode_keeps_four_choices(self):
        self.modify('pack.json',lambda m:m['ir']['controls'][-2].update(id='mode'))
        with self.assertRaises(ValueError): validate(self.root)
    def test_capture_hash_checked(self):
        self.bank['states'][0]['sha256']='0'*64;self.save_bank()
        with self.assertRaises(ValueError): validate(self.root)
    def test_rotary_ir_type_accepted(self):
        self.modify('visual/visual.json',lambda v:v['hardware'].append(dict(id='ir_type',style='rotary',position=[.5,.5],size=.1)))
        validate(self.root)
    def test_rotary_labels_validate_geometry_and_identity_count(self):
        original=json.loads((self.root/'visual/visual.json').read_text(encoding='utf-8'))
        rotary=dict(id='ir_type',style='rotary',position=[.5,.5],size=.17,rotary_angles=[345,675],
                    choice_labels=[[.1,.1,.1,.05] for _ in range(12)])
        for change in [None,dict(rotary_angles=[675,345]),dict(rotary_angles=[0,721]),
                       dict(rotary_angles=[float('nan'),675]),dict(choice_labels=[[.9,.9,.2,.2]]*12),
                       dict(choice_labels=[[.1,.1,.1,.05]]*11),dict(style='default')]:
            visual=json.loads(json.dumps(original));item=dict(rotary)
            if change: item.update(change)
            visual['hardware'].append(item)
            (self.root/'visual/visual.json').write_text(json.dumps(visual),encoding='utf-8')
            if change:
                with self.assertRaises(ValueError): validate(self.root)
            else: validate(self.root)
    def test_direct_path_metadata(self):
        self.bank['types'][8]['direct_path']=dict(delay_samples=0,gains=[.05,.05]);self.save_bank()
        validate(self.root)
        self.bank['types'][8]['direct_path']['delay_samples']=64;self.save_bank()
        with self.assertRaises(ValueError): validate(self.root)
    def test_direct_path_invalid_gain(self):
        self.bank['types'][8]['direct_path']=dict(delay_samples=0,gains=[float('nan'),.05]);self.save_bank()
        with self.assertRaises(ValueError): validate(self.root)
    def test_modulation_calibration(self):
        self.bank['types'][8]['modulation']=dict(shape='diffuse',rate_hz=.547,depth_ms=[0,3.76,8.04]);self.save_bank()
        validate(self.root)
    def test_modulation_invalid_metadata(self):
        for change in [dict(shape='unknown'), dict(rate_hz=float('nan')), dict(rate_hz=0),
                       dict(rate_hz=9), dict(depth_ms=[0,2]), dict(depth_ms=[1,2,3]),
                       dict(depth_ms=[0,3,2]), dict(depth_ms=[0,2,21]), dict(extra=1)]:
            with self.subTest(change=change):
                self.bank['types'][8]['modulation']=dict(shape='diffuse',rate_hz=.5,depth_ms=[0,1,2])
                self.bank['types'][8]['modulation'].update(change);self.save_bank()
                with self.assertRaises(ValueError): validate(self.root)

    def test_compact_hybrid_bank_and_bounds(self):
        self.bank['version'] = 2
        for typ in self.bank['types']:
            typ['late'] = dict(mode='diffuse', scale=1, onset=200)
        for state in self.bank['states']:
            state['late'] = dict(t60=[1., .3], gain=[.1, .1], echo_samples=800)
        self.save_bank()
        output = self.root.parent/'runtime-hybrid'
        package(self.root, output)
        validate(output)
        for bad in [None, dict(t60=[91, 1]), dict(gain=[float('nan'), 0]),
                    dict(echo_samples=72001), dict(echo_samples=True)]:
            original = self.bank['states'][0]['late']
            self.bank['states'][0]['late'] = dict(original, **bad) if bad else None
            self.save_bank()
            with self.assertRaises(ValueError):
                validate(self.root)
            self.bank['states'][0]['late'] = original

    def test_adaptive_hybrid_onset_matches_decay_axis(self):
        for typ in self.bank['types']:
            typ['late'] = dict(mode='diffuse', scale=1, onset=200)
        for state in self.bank['states']:
            state['late'] = dict(t60=[1., .3], gain=[.1, .1], echo_samples=800)
        for version, onset, valid in [(3, [0, 500], True), (3, [0], False),
                                      (3, [0, 144001], False), (3, [False, 500], False),
                                      (2, [0, 500], False)]:
            with self.subTest(version=version, onset=onset):
                self.bank['version'] = version
                self.bank['types'][0]['late']['onset'] = onset
                self.save_bank()
                if valid:
                    validate(self.root)
                else:
                    with self.assertRaises(ValueError):
                        validate(self.root)


# Inherited tests target NAM-only fixtures and must not run on the IR fixture.
for _name in tuple(dir(PackFormatTests)):
    if _name.startswith('test_') and _name not in IRPackTests.__dict__:
        setattr(IRPackTests,_name,None)

if __name__=='__main__': unittest.main()
