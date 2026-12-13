"""Format regression: reject malformed packs and keep runtime exports source-free."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from pack_tool import validate,package

def _write_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data),encoding='utf-8')

def _make_nam(in_channels):
    return {'sample_rate':48000,'config':{'in_channels':in_channels},'weights':[0.1,-0.1]}

def _make_svg(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path d="M10 10 H90"/></svg>',encoding='utf-8')

def _make_base_render(**overrides):
    render={
        'body_top':'#222428','body_bottom':'#14161a','silk':'#f0f0f0','finish':'powder','edge':'cast',
        'grain':0.15,'seed':101,'labels':'artwork','knob_style':'knurled',
        'knob_skirt':'#181a1e','knob_cap':'#262930','pointer':'#f2f2f2',
        'footswitch_style':'chrome','footswitch_size':0.14,'led_color':'#ff3529',
    }
    render.update(overrides)
    return render

def _create_synthetic_parametric_pack(root,*,pack_id='fixture-dist',name='Fixture Dist',
                                      manufacturer='Pedal Lab Factory',effect_types=('Distortion',),
                                      controls=None,hardware=None,render=None,extra_visual=None,
                                      include_authoring=True,include_captures=True):
    if controls is None:
        controls=[
            {'id':'gain','name':'Distortion','type':'knob','min':0,'max':10,'default':5},
            {'id':'tone','name':'Filter','type':'knob','min':0,'max':10,'default':5},
            {'id':'aux1','name':'Volume','type':'knob','min':0,'max':10,'default':5},
        ]
    conditioned=sum(1 for c in controls if c['type']!='post_level_db')
    if hardware is None:
        hardware=[
            {'id':'gain','label':'DIST','position':[0.28,0.28],'size':0.14},
            {'id':'tone','label':'FILT','position':[0.50,0.28],'size':0.14},
            {'id':'aux1','label':'VOL','position':[0.72,0.28],'size':0.14},
        ]
    visual={
        'version':1,
        'dimensions_mm':[78,103,49],
        'outline':[[0,0],[1,0],[1,1],[0,1]],
        'stomp':[0.5,0.82],
        'led':None,
        'artwork':'visual/artwork.svg',
        'render':_make_base_render() if render is None else render,
        'hardware':hardware,
    }
    if extra_visual:
        visual.update(extra_visual)
    manifest={
        'schema_version':1,
        'pack_version':'0.1.0',
        'id':pack_id,
        'name':name,
        'manufacturer':manufacturer,
        'effect_types':list(effect_types),
        'visual':'visual/visual.json',
        'parametric':{
            'lite':'parametric/fixture-lite.nam',
            'full':'parametric/fixture-full.nam',
            'controls':controls,
            'anchor_presets':['anchor.nam'],
        },
    }
    if include_captures:
        manifest['captures']=['raw-capture.nam']
    _write_json(root/'pack.json',manifest)
    _write_json(root/'visual/visual.json',visual)
    _make_svg(root/'visual/artwork.svg')
    if extra_visual and 'hardware_artwork' in extra_visual:
        _make_svg(root/extra_visual['hardware_artwork'])
    _write_json(root/'parametric/fixture-lite.nam',_make_nam(1+conditioned))
    _write_json(root/'parametric/fixture-full.nam',_make_nam(1+conditioned))
    if include_authoring:
        (root/'authoring').mkdir(parents=True,exist_ok=True)
        (root/'authoring/notes.txt').write_text('draft',encoding='utf-8')
    return root

class PackFormatTests(unittest.TestCase):
    def setUp(self):
        self.test_parent=(Path(__file__).resolve().parents[1]/'build'/'pack-format-fixtures').resolve()
        self.test_parent.mkdir(parents=True,exist_ok=True)
        self.temporary=tempfile.TemporaryDirectory(dir=self.test_parent)
        self.source=_create_synthetic_parametric_pack(Path(self.temporary.name)/'src_pack')
        self.root=Path(self.temporary.name)/'pack'
        package(self.source,self.root)
    def tearDown(self):
        self.assertTrue(Path(self.temporary.name).resolve().is_relative_to(self.test_parent))
        self.temporary.cleanup()
    def modify(self,relative,edit):
        path=self.root/relative;data=json.loads(path.read_text(encoding='utf-8'));edit(data)
        path.write_text(json.dumps(data),encoding='utf-8')
    def test_capture_free_export(self):
        manifest,_,_=validate(self.root)
        self.assertNotIn('captures',manifest)
        self.assertNotIn('anchor_presets',manifest['parametric'])
        self.assertEqual(len(list(self.root.rglob('*.nam'))),2)
        self.assertTrue((self.root/'checksums.json').is_file())
    def test_browser_metadata(self):
        manifest,_,_=validate(self.root)
        self.assertEqual(manifest['manufacturer'],'Pedal Lab Factory')
        self.assertEqual(manifest['effect_types'],['Distortion'])
        self.modify('pack.json',lambda d:(d.pop('manufacturer'),d.pop('effect_types')))
        validate(self.root)  # Old packs remain valid.
    def test_invalid_browser_metadata(self):
        for change in ({'manufacturer':''},{'manufacturer':42},{'effect_types':'Tools'},
                       {'effect_types':[]},{'effect_types':['Tools','Tools']},{'effect_types':[7]}):
            with self.subTest(change=change):
                self.modify('pack.json',lambda d:d.update(manufacturer='Pedal Lab Factory',effect_types=['Distortion']))
                self.modify('pack.json',lambda d:d.update(change))
                with self.assertRaises(ValueError):validate(self.root)
    def test_unsafe_path(self):
        self.modify('pack.json',lambda d:d.update(visual='../outside.json'))
        with self.assertRaises(ValueError):validate(self.root)
    def test_unknown_role(self):
        self.modify('pack.json',lambda d:d['parametric']['controls'][0].update(id='unbound'))
        with self.assertRaises(ValueError):validate(self.root)
    def test_duplicate_role(self):
        self.modify('pack.json',lambda d:d['parametric']['controls'][1].update(id='gain'))
        with self.assertRaises(ValueError):validate(self.root)
    def test_role_type_mismatch(self):
        self.modify('pack.json',lambda d:d['parametric']['controls'][0].update(type='post_level_db'))
        with self.assertRaises(ValueError):validate(self.root)
    def test_bad_default(self):
        self.modify('pack.json',lambda d:d['parametric']['controls'][0].update(default=11))
        with self.assertRaises(ValueError):validate(self.root)
    def test_nonfinite_dimension(self):
        self.modify('visual/visual.json',lambda d:d.update(dimensions_mm=[80,float('nan'),36]))
        with self.assertRaises(ValueError):validate(self.root)
    def test_independent_footswitch_geometry(self):
        self.modify('visual/visual.json', lambda d: d.update(
            stomp=[.5, .8], stomp_hit_area=[.43, .72, .14, .16], stomp_diameter_mm=14))
        validate(self.root)
        for area in ([.43, .72, .14], [True, .72, .14, .16],
                     [.43, .72, 0, .16], [.43, .72, .6, .16], [.43, .4, .14, .2]):
            with self.subTest(area=area):
                self.modify('visual/visual.json', lambda d: d.update(stomp_hit_area=area))
                with self.assertRaises(ValueError):
                    validate(self.root)
        self.modify('visual/visual.json', lambda d: d.update(
            stomp_hit_area=[.43, .72, .14, .16], stomp_diameter_mm=1))
        with self.assertRaises(ValueError):
            validate(self.root)
    def test_unbound_hardware(self):
        self.modify('visual/visual.json',lambda d:d['hardware'][0].update(id='absent'))
        with self.assertRaises(ValueError):validate(self.root)
    def test_duplicate_hardware(self):
        self.modify('visual/visual.json',lambda d:d['hardware'].append(copy.deepcopy(d['hardware'][0])))
        with self.assertRaises(ValueError):validate(self.root)
    def test_concave_outline(self):
        self.modify('visual/visual.json',lambda d:d.update(outline=[[0,0],[1,0],[.4,.4],[1,1],[0,1]]))
        with self.assertRaises(ValueError):validate(self.root)
    def test_star_outline(self):
        self.modify('visual/visual.json',lambda d:d.update(outline=[[.5,0],[.8,1],[0,.4],[1,.4],[.2,1]]))
        with self.assertRaises(ValueError):validate(self.root)
    def test_model_condition_mismatch(self):
        self.modify('parametric/fixture-lite.nam',lambda d:d['config'].update(in_channels=99))
        with self.assertRaises(ValueError):validate(self.root)
    def test_render_recipe_survives_export(self):
        visual=json.loads((self.root/'visual/visual.json').read_text(encoding='utf-8'))
        self.assertEqual(visual['render']['knob_style'],'knurled')
        self.assertEqual(visual['render']['labels'],'artwork')
        self.assertIsNone(visual['led'])
        self.assertFalse((self.root/'authoring').exists())
        self.assertNotIn('<text',(self.root/'visual/artwork.svg').read_text(encoding='utf-8'))
    def test_render_rejects_bad_values(self):
        original=json.loads((self.root/'visual/visual.json').read_text(encoding='utf-8'))
        cases=[('finish','unknown'),('edge','perspective'),('labels','both'),
               ('knob_style','invented'),('footswitch_style','invented'),('body_top','red'),
               ('knob_cap','#ff001122'),('grain',float('nan')),('grain',True),
               ('footswitch_size',.9),('seed',1.5),('seed',True),('seed',-1),('seed',65536)]
        for key,value in cases:
            with self.subTest(key=key,value=value):
                visual=copy.deepcopy(original);visual['render'][key]=value
                (self.root/'visual/visual.json').write_text(json.dumps(visual),encoding='utf-8')
                with self.assertRaises(ValueError):validate(self.root)
    def test_render_rejects_missing_and_unknown_fields(self):
        self.modify('visual/visual.json',lambda d:d['render'].update(typo='ignored'))
        with self.assertRaises(ValueError):validate(self.root)
        self.modify('visual/visual.json',lambda d:d['render'].pop('typo'))
        self.modify('visual/visual.json',lambda d:d['render'].pop('pointer'))
        with self.assertRaises(ValueError):validate(self.root)

    def test_side_jack_positions_and_wide_enclosure_footswitch(self):
        for positions in ({'y': .3}, {'left_y': .49, 'right_y': .68}):
            with self.subTest(positions=positions):
                self.modify('visual/visual.json',lambda d:d.update(side_jacks={**positions, 'metal':'nickel'}))
                self.modify('visual/visual.json',lambda d:d['render'].update(footswitch_size=.0814))
                validate(self.root)
        for positions in ({'left_y': .49}, {'y': .3, 'left_y': .49, 'right_y': .68},
                          {'left_y': .04, 'right_y': .68}, {'y': True}):
            with self.subTest(positions=positions):
                self.modify('visual/visual.json',lambda d:d.update(side_jacks={**positions, 'metal':'nickel'}))
                with self.assertRaises(ValueError):
                    validate(self.root)
    def test_artwork_labels_need_asset(self):
        self.modify('visual/visual.json',lambda d:d.pop('artwork'))
        with self.assertRaises(ValueError):validate(self.root)
    def test_legacy_visual_without_recipe_still_loads(self):
        self.modify('visual/visual.json',lambda d:d.pop('render'))
        validate(self.root)
    def test_hardware_overlay_is_exported_without_authoring(self):
        source=_create_synthetic_parametric_pack(
            Path(self.temporary.name)/'src_treadle',
            pack_id='fixture-treadle',
            render=_make_base_render(footswitch_style='rubber',led_color='#ff3529'),
            extra_visual={'treadle_size':[0.80,0.28],'hardware_artwork':'visual/hardware.svg'},
        )
        output=Path(self.temporary.name)/'treadle'
        package(source,output)
        visual=json.loads((output/'visual/visual.json').read_text(encoding='utf-8'))
        source_visual=json.loads((source/'visual/visual.json').read_text(encoding='utf-8'))
        self.assertEqual(visual['treadle_size'],source_visual['treadle_size'])
        self.assertEqual(visual['render']['led_color'],'#ff3529')
        self.assertTrue((output/visual['hardware_artwork']).is_file())
        self.assertFalse((output/'authoring').exists())
        for name in ['artwork.svg','hardware.svg']:
            self.assertNotIn('<text',(output/'visual'/name).read_text(encoding='utf-8'))
    def test_new_physical_fields_reject_invalid_metadata(self):
        original=json.loads((self.root/'visual/visual.json').read_text(encoding='utf-8'))
        cases=[('panel_break',.9),('panel_break',float('nan')),
               ('treadle_size',[.84,.34]),('hardware_artwork','../outside.svg')]
        for key,value in cases:
            with self.subTest(key=key):
                visual=copy.deepcopy(original);visual[key]=value
                (self.root/'visual/visual.json').write_text(json.dumps(visual),encoding='utf-8')
                with self.assertRaises(ValueError):validate(self.root)
    def test_slide_requires_two_real_mode_choices(self):
        self.modify('visual/visual.json',lambda d:d['hardware'][0].update(style='slide'))
        with self.assertRaises(ValueError):validate(self.root)
    def test_optional_led_colour_is_validated(self):
        self.modify('visual/visual.json',lambda d:d['render'].update(led_color='red'))
        with self.assertRaises(ValueError):validate(self.root)
    def test_treadle_cannot_overhang_face(self):
        self.modify('visual/visual.json',lambda d:d['render'].update(footswitch_style='rubber'))
        self.modify('visual/visual.json',lambda d:d.update(treadle_size=[.84,.9]))
        with self.assertRaises(ValueError):validate(self.root)
    def test_tcd_export_separates_internal_and_front_controls(self):
        controls=[
            {'id':'gain','name':'Drive','type':'knob','min':0,'max':10,'default':5},
            {'id':'tone','name':'Tone','type':'knob','min':0,'max':10,'default':5},
            {'id':'aux1','name':'Bass','type':'knob','min':0,'max':10,'default':5},
            {'id':'aux2','name':'Mid','type':'knob','min':0,'max':10,'default':5},
            {'id':'level','name':'Level','type':'post_level_db','min':-24,'max':12,'default':0},
            {'id':'mode','name':'Mode','type':'switch','choices':['LP','HP'],'default':0},
            {'id':'sw1','name':'Fat','type':'switch','choices':['Off','On'],'default':0},
            {'id':'sw2','name':'Diode','type':'switch','choices':['Sym','Asym'],'default':0},
        ]
        hardware=[
            {'id':'gain','label':'DRV','position':[0.22,0.22],'size':0.12},
            {'id':'tone','label':'TONE','position':[0.50,0.22],'size':0.12},
            {'id':'aux1','label':'BASS','position':[0.78,0.22],'size':0.12},
            {'id':'aux2','label':'MID','position':[0.25,0.44],'size':0.12},
            {'id':'level','label':'LVL','position':[0.75,0.44],'size':0.12},
            {'id':'mode','label':'MODE','position':[0.50,0.44],'size':0.08,'style':'toggle'},
        ]
        source=_create_synthetic_parametric_pack(
            Path(self.temporary.name)/'src_internal_sw',
            pack_id='fixture-internal-sw',controls=controls,hardware=hardware,
        )
        output=Path(self.temporary.name)/'tcd';package(source,output)
        manifest,_,_=validate(output)
        visual=json.loads((output/'visual/visual.json').read_text(encoding='utf-8'))
        self.assertIn('sw1',[c['id'] for c in manifest['parametric']['controls']])
        self.assertIn('sw2',[c['id'] for c in manifest['parametric']['controls']])
        self.assertEqual(len(visual['hardware']),6)
        self.assertFalse({'sw1','sw2'} & {h['id'] for h in visual['hardware']})
        self.assertEqual(next(h for h in visual['hardware'] if h['id']=='mode')['style'],'toggle')
        self.assertFalse((output/'authoring').exists())
        self.assertNotIn('<text',(output/'visual/artwork.svg').read_text(encoding='utf-8'))
    def test_toggle_requires_real_mode_binding(self):
        self.modify('visual/visual.json',lambda d:d['hardware'][0].update(style='toggle'))
        with self.assertRaises(ValueError):validate(self.root)
    def test_animals_export_preserves_audio_and_outlined_acrylic_recipe(self):
        controls=[
            {'id':'gain','name':'Distortion','type':'knob','min':0,'max':10,'default':5},
            {'id':'tone','name':'Filter','type':'knob','min':0,'max':10,'default':5},
            {'id':'level','name':'Volume','type':'post_level_db','min':-24,'max':12,'default':0},
        ]
        hardware=[
            {'id':'gain','label':'DIST','position':[0.28,0.28],'size':0.14},
            {'id':'tone','label':'FILT','position':[0.50,0.28],'size':0.14},
            {'id':'level','label':'VOL','position':[0.72,0.28],'size':0.14},
        ]
        source=_create_synthetic_parametric_pack(
            Path(self.temporary.name)/'src_acrylic',
            pack_id='fixture-acrylic',
            controls=controls,hardware=hardware,
            render=_make_base_render(knob_style='acrylic'),
        )
        output=Path(self.temporary.name)/'acrylic';package(source,output)
        manifest,_,_=validate(output)
        original=json.loads((source/'pack.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['parametric']['controls'],original['parametric']['controls'])
        self.assertEqual([c['id'] for c in manifest['parametric']['controls']],['gain','tone','level'])
        self.assertEqual(manifest['parametric']['controls'][2]['type'],'post_level_db')
        visual=json.loads((output/'visual/visual.json').read_text(encoding='utf-8'))
        self.assertEqual(visual['render']['knob_style'],'acrylic')
        self.assertEqual(visual['render']['labels'],'artwork')
        self.assertEqual({h['id'] for h in visual['hardware']},{'gain','tone','level'})
        self.assertNotIn('<text',(output/'visual/artwork.svg').read_text(encoding='utf-8'))
        self.assertFalse((output/'authoring').exists())
        self.assertEqual(len(list(output.rglob('*.nam'))),2)
        for quality in ['lite','full']:
            model=manifest['parametric'][quality]
            self.assertEqual((source/model).read_bytes(),(output/model).read_bytes())
    def test_existing_output_is_preserved(self):
        with self.assertRaises(ValueError):package(self.root,self.root)
        validate(self.root)
    def test_native_generic_rotary_switch_has_no_choice_cap(self):
        source=Path(__file__).resolve().parents[1]/'Pedal Pack'/'Nepho Reverb'
        output=Path(self.temporary.name)/'bigsky_dsp';package(source,output)
        manifest,_,_=validate(output)
        type_ctrl=next(c for c in manifest['native']['controls'] if c['id']=='param1')
        self.assertEqual(type_ctrl['type'],'switch')
        self.assertEqual(len(type_ctrl['choices']),12)
        visual=json.loads((output/'visual/visual.json').read_text(encoding='utf-8'))
        self.assertEqual(next(h for h in visual['hardware'] if h['id']=='param1')['style'],'rotary')
    def test_rack_unit_scale_multi_controls_stomps_leds_and_jacks(self):
        source=Path(__file__).resolve().parents[1]/'Pedal Pack'/'Nepho Reverb'
        output=Path(self.temporary.name)/'rack_unit';package(source,output)
        def make_rack_pack(d):
            controls=[]
            for i in range(1,17):
                controls.append({'id':f'param{i}','name':f'Knob {i}','type':'knob','min':0,'max':10,'default':5})
            controls.append({'id':'param17','name':'Tap','type':'switch','choices':['Off','On'],'default':0})
            controls.append({'id':'param18','name':'Preset','type':'switch','choices':['A','B','C'],'default':0})
            controls.append({'id':'param19','name':'BypassBtn','type':'switch','choices':['Off','On'],'default':1})
            d['native']['controls']=controls
        def make_rack_visual(d):
            d['dimensions_mm']=[482.6,88.9,220.0]
            d['stomp']=None
            d.pop('stomp_hit_area',None)
            d.pop('stomp_diameter_mm',None)
            d['led']=None
            d['render']['footswitch_style']='button'
            d['render']['footswitch_size']=0.03
            d['hardware']=[
                {'id':f'param{i}','label':f'K{i}','position':[0.05+0.05*i,0.4],'size':0.025}
                for i in range(1,17)
            ]+[
                {'id':'param17','label':'TAP','position':[0.1,0.8],'size':0.03,'style':'footswitch'},
                {'id':'param18','label':'PRESET','position':[0.2,0.8],'size':0.03,'style':'footswitch_brass'},
                {'id':'param19','label':'BYP','position':[0.9,0.8],'size':0.025,'style':'button'},
            ]
            d['leds']=[
                {'position':[0.08,0.2],'color':'#58f0d0','size':0.012,'bind':'enabled'},
                {'position':[0.12,0.2],'color':'#ffaa22','size':0.012,'bind':'param17'},
                {'position':[0.16,0.2],'color':'#ff3529','size':0.012,'bind':'param18','choice':0},
                {'position':[0.18,0.2],'color':'#ff3529','size':0.012,'bind':'param18','choice':1},
                {'position':[0.20,0.2],'color':'#ff3529','size':0.012,'bind':'param18','choice':2},
            ]
            d['side_jacks']={'left_y':[0.3,0.7],'right_y':[0.3,0.7],'metal':'nickel'}
        pack_path=output/'pack.json';data=json.loads(pack_path.read_text(encoding='utf-8'));make_rack_pack(data)
        pack_path.write_text(json.dumps(data),encoding='utf-8')
        vis_path=output/'visual/visual.json';vdata=json.loads(vis_path.read_text(encoding='utf-8'));make_rack_visual(vdata)
        vis_path.write_text(json.dumps(vdata),encoding='utf-8')
        validate(output)
        # Invalid LED binding/choice is rejected
        vdata['leds'][0]={'position':[0.08,0.2],'bind':'nonexistent'}
        vis_path.write_text(json.dumps(vdata),encoding='utf-8')
        with self.assertRaises(ValueError):validate(output)
        vdata['leds'][0]={'position':[0.08,0.2],'bind':'param18','choice':5}
        vis_path.write_text(json.dumps(vdata),encoding='utf-8')
        with self.assertRaises(ValueError):validate(output)
        # Stomp hit area rejected when stomp is null
        vdata['leds']=[]
        vdata['stomp_hit_area']=[0.4,0.7,0.2,0.2]
        vis_path.write_text(json.dumps(vdata),encoding='utf-8')
        with self.assertRaises(ValueError):validate(output)
        # Fader styles (fader_v / fader_h) and momentary two-state switches
        vdata.pop('stomp_hit_area',None)
        vdata['hardware'][0]={'id':'param1','label':'100Hz','position':[0.1,0.4],'size':0.05,'style':'fader_v','fader_size':[0.03,0.22]}
        vdata['hardware'][1]={'id':'param2','label':'PAN','position':[0.2,0.4],'size':0.05,'style':'fader_h'}
        vdata['hardware'][-3]={'id':'param17','label':'TAP','position':[0.1,0.8],'size':0.03,'style':'footswitch','momentary':True}
        vis_path.write_text(json.dumps(vdata),encoding='utf-8')
        validate(output)
        # Momentary rejected on 3-choice switch or knob
        vdata['hardware'][-2]={'id':'param18','label':'PRESET','position':[0.2,0.8],'size':0.03,'style':'footswitch_brass','momentary':True}
        vis_path.write_text(json.dumps(vdata),encoding='utf-8')
        with self.assertRaises(ValueError):validate(output)
        # Fader rejected on switch parameter
        vdata['hardware'][-2]={'id':'param18','label':'PRESET','position':[0.2,0.8],'size':0.03,'style':'fader_v'}
        vis_path.write_text(json.dumps(vdata),encoding='utf-8')
        with self.assertRaises(ValueError):validate(output)

if __name__=='__main__':unittest.main()
