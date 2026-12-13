"""Validate authoring packs and export capture-free Pedal Lab runtime folders."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path
import shutil
import struct
import array

ROLES = {'gain', 'tone', 'aux1', 'aux2', 'level', 'mode', 'sw1', 'sw2'}
IR_ROLES = {'gain', 'tone', 'aux1', 'aux2', 'level', 'ir_type', 'mix'}

def validate_ir_bank(root, definition):
    if definition.get('version') != 1 or definition.get('sample_rate') != 48000:
        raise ValueError('Unsupported IR engine')
    bank_path = asset(root, definition['bank'])
    bank = read(bank_path)
    if type(bank.get('version')) is not int or bank['version'] not in (1, 2, 3) or bank.get('sample_rate') != 48000 or bank.get('matrix_channels') != 'LL,RL,LR,RR':
        raise ValueError('Unsupported stereo IR bank')
    hybrid = bank['version'] >= 2
    if len(bank.get('types', [])) != 12 or not 1 <= len(bank.get('states', [])) <= 512:
        raise ValueError('IR bank needs all 12 types and 1..512 states')
    def axis(values):
        if not isinstance(values, list) or not 1 <= len(values) <= 9:
            raise ValueError('Invalid IR axis')
        for v in values: numeric(v, 0, 1)
        if values[0] != 0 or (len(values)>1 and values[-1] != 1) or any(a>=b for a,b in zip(values,values[1:])):
            raise ValueError('IR axes must be ordered and cover their range')
    expected=[]
    for i,t in enumerate(bank['types']):
        if t['index'] != i or t['secondary_mode'] not in {'predelay','feedback'}:
            raise ValueError('Invalid IR type identity or secondary control')
        if hybrid:
            late = t.get('late')
            if (not isinstance(late,dict) or set(late) != {'mode','scale','onset'}
                    or late['mode'] not in ('diffuse','echo')):
                raise ValueError('Invalid hybrid tail topology')
            numeric(late['scale'],.35,2.5)
            onset = late['onset']
            if bank['version'] == 3 and isinstance(onset,list) and len(onset) == len(t['decay']):
                onsets = onset
            else:
                onsets = [onset]
            for value in onsets:
                if type(value) is not int:
                    raise ValueError('Expected an integer hybrid onset')
                numeric(value,0,144000)
        for k in ['decay','tone','secondary']: axis(t[k])
        if 'modulation' in t:
            mod=t['modulation']
            if not isinstance(mod,dict) or set(mod)!={'shape','rate_hz','depth_ms'} or mod['shape'] not in {'sine','diffuse'}:
                raise ValueError('Invalid modulation calibration')
            numeric(mod['rate_hz'],.01,8)
            depth=mod['depth_ms']
            if not isinstance(depth,list) or len(depth)!=3: raise ValueError('Modulation needs three depths')
            for value in depth: numeric(value,0,20)
            if depth[0]!=0 or any(a>b for a,b in zip(depth,depth[1:])): raise ValueError('Modulation depths must start at zero and be monotonic')
        if 'direct_path' in t:
            direct=t['direct_path']
            if type(direct.get('delay_samples')) is not int or not 0 <= direct['delay_samples'] <= 96000:
                raise ValueError('Invalid direct-path delay')
            if not isinstance(direct.get('gains'),list) or len(direct['gains'])!=2: raise ValueError('Direct path needs two gains')
            for g in direct['gains']: numeric(g,-4,4)
        if 'predelay_ms' in t:
            times=t['predelay_ms']
            if not 2 <= len(times) <= 33 or times[0] != 0: raise ValueError('Invalid predelay calibration')
            for v in times: numeric(v,0,2000)
            if any(a>b for a,b in zip(times,times[1:])): raise ValueError('Predelay must be monotonic')
        for d in range(len(t['decay'])):
            for tone in range(len(t['tone'])):
                for s in range(len(t['secondary'])): expected.append((i,d,tone,s))
    if len(expected) != len(bank['states']): raise ValueError('Incomplete IR grid')
    files={bank_path}
    checked={}
    for state, coord in zip(bank['states'], expected):
        if tuple(state[k] for k in ['type','d','t','s']) != coord: raise ValueError('IR grid order mismatch')
        samples=state['samples']
        if type(samples) is not int or not 32 <= samples <= 48000*(3 if hybrid else 180): raise ValueError('Invalid IR sample count')
        if hybrid:
            late = state.get('late')
            if not isinstance(late,dict) or set(late) != {'t60','gain','echo_samples'}:
                raise ValueError('Invalid hybrid tail state')
            numeric(late['echo_samples'],96,72000)
            for field, low, high in [('t60',.05,90), ('gain',0,4)]:
                values = late[field]
                if not isinstance(values,list) or len(values) != 2:
                    raise ValueError('Hybrid tail requires two bands')
                for value in values:
                    numeric(value,low,high)
        direct=bank['types'][state['type']].get('direct_path')
        if direct and any(direct['gains']) and direct['delay_samples']>=samples: raise ValueError('Direct path exceeds matrix')
        path=asset(root,state['file']); files.add(path)
        if path.suffix.lower() != '.wav': raise ValueError('IR must be a WAV matrix')
        if path not in checked:
            raw=path.read_bytes()
            if raw[:4]!=b'RIFF' or raw[8:12]!=b'WAVE': raise ValueError('Invalid IR WAV')
            pos=12; fmt=None; audio=None
            while pos+8<=len(raw):
                tag,size=struct.unpack_from('<4sI',raw,pos)
                chunk=raw[pos+8:pos+8+size]
                if len(chunk)!=size: raise ValueError('Truncated IR WAV')
                if tag==b'fmt ':
                    if size<16: raise ValueError('Invalid IR format')
                    fmt=struct.unpack_from('<HHIIHH',chunk)
                    if fmt[0]==0xfffe and size>=40: fmt=(struct.unpack_from('<I',chunk,24)[0],)+fmt[1:]
                elif tag==b'data': audio=chunk
                pos+=8+size+(size&1)
            if fmt is None or fmt[0]!=3 or fmt[1]!=4 or fmt[2]!=48000 or fmt[4]!=16 or fmt[5]!=32 or audio is None or len(audio)%16:
                raise ValueError('IR requires a 48k float32 2x2 matrix')
            values=array.array('f'); values.frombytes(audio)
            if not all(math.isfinite(v) for v in values): raise ValueError('Nonfinite IR sample')
            checked[path]=(len(audio)//16,hashlib.sha256(raw).hexdigest())
        if checked[path][0]!=samples: raise ValueError('IR sample count differs from manifest')
        if 'sha256' in state and state['sha256']!=checked[path][1]: raise ValueError('IR SHA-256 differs from captured asset')
    return files

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def asset(root, name):
    relative = Path(name)
    if not name or relative.is_absolute() or '..' in relative.parts or ':' in name:
        raise ValueError(f'Unsafe asset path: {name}')
    result = (root / relative).resolve()
    if not result.is_relative_to(root.resolve()) or not result.is_file():
        raise ValueError(f'Missing or escaping asset: {name}')
    return result

def numeric(value, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'Expected finite number in {low}..{high}: {value}')

RENDER_ENUMS = {
    'finish': ['powder', 'crinkle', 'sparkle', 'bead', 'illustrated'],
    'edge': ['rounded', 'folded', 'cast'], 'labels': ['generated', 'artwork'],
    'knob_style': ['fluted', 'boss', 'acrylic', 'smooth', 'knurled', 'scalloped'],
    'footswitch_style': ['chrome', 'brass', 'rubber', 'button'],
}
RENDER_COLOURS = ['body_top', 'body_bottom', 'silk', 'knob_cap', 'knob_skirt', 'pointer']
MAX_CONTROLS = 32
MAX_PANEL_LEDS = 64

def validate_render(visual):
    if 'render' not in visual: return
    recipe = visual['render']
    keys = set(RENDER_ENUMS) | set(RENDER_COLOURS) | {'grain', 'seed', 'footswitch_size'}
    if not isinstance(recipe, dict) or not keys <= set(recipe) or set(recipe) - keys - {'led_color'}:
        raise ValueError('Render recipe needs the complete supported fields; unknown fields are rejected')
    for key, choices in RENDER_ENUMS.items():
        if recipe[key] not in choices: raise ValueError(f'Unknown render style: {key}')
    for key in RENDER_COLOURS + (['led_color'] if 'led_color' in recipe else []):
        if not isinstance(recipe[key], str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', recipe[key]):
            raise ValueError(f'Expected #RRGGBB: {key}')
    numeric(recipe['grain'], 0, 1); numeric(recipe['footswitch_size'], .02, .5)
    if type(recipe['seed']) is not int or not 0 <= recipe['seed'] <= 65535:
        raise ValueError('Texture seed must be an integer in 0..65535')
    if recipe['labels'] == 'artwork' and not visual.get('artwork'):
        raise ValueError('Artwork labels require an artwork asset')

def validate_browser_metadata(manifest):
    def token(value):
        return isinstance(value, str) and 0 < len(value.encode('utf-8')) <= 120 and value.strip(' ') and all(ord(c) >= 32 for c in value)
    if 'manufacturer' in manifest and not token(manifest['manufacturer']):
        raise ValueError('Invalid manufacturer')
    if 'effect_types' in manifest:
        types = manifest['effect_types']
        if not isinstance(types, list) or not 1 <= len(types) <= 16 or not all(token(t) for t in types) or len(set(types)) != len(types):
            raise ValueError('effect_types requires 1 to 16 unique category names')

def validate(root):
    manifest = read(root / 'pack.json')
    validate_browser_metadata(manifest)
    if manifest.get('schema_version') != 1 or not manifest.get('id') or not manifest.get('pack_version'):
        raise ValueError('Requires schema_version=1, stable id and pack_version')
    engine_keys = [key for key in ('parametric', 'ir', 'native', 'loader') if key in manifest]
    if len(engine_keys) != 1: raise ValueError('Choose exactly one audio engine')
    engine_key = engine_keys[0]
    is_ir = engine_key == 'ir'
    is_native = engine_key == 'native'
    is_loader = engine_key == 'loader'
    pm = manifest[engine_key]
    native_roles = (ROLES - {'level'}) | {'mix'} | {f'param{i}' for i in range(1, MAX_CONTROLS + 1)}
    loader_roles = ROLES | {'mix'} | {f'param{i}' for i in range(1, MAX_CONTROLS + 1)}
    if is_native and (not isinstance(pm, dict) or set(pm) != {'version', 'platform', 'module', 'controls'} or
                      type(pm['version']) is not int or pm['version'] != 1 or pm['platform'] != 'windows-x64'):
        raise ValueError('Unsupported native DSP contract')
    if is_loader and (not isinstance(pm, dict) or set(pm) != {'version', 'kind', 'controls'} or
                      type(pm['version']) is not int or pm['version'] != 1 or pm['kind'] not in {'ir', 'nam'}):
        raise ValueError('Unsupported loader engine contract')
    controls = pm['controls']
    roles = [c['id'] for c in controls]
    allowed_roles = native_roles if is_native else loader_roles if is_loader else IR_ROLES if is_ir else ROLES
    if len(set(roles)) != len(roles) or not set(roles) <= allowed_roles:
        raise ValueError('Duplicate or unsupported parameter role')
    conditioned = 0
    for c in controls:
        kind = c['type']
        is_generic_native = (is_native or is_loader) and c['id'].startswith('param')
        if (c['id']=='level') != (kind=='post_level_db') or (
                (not is_generic_native and (c['id'] in {'mode','sw1','sw2','ir_type'}) != (kind=='switch')) or
                (is_generic_native and kind not in {'knob', 'switch'})):
            raise ValueError('Parameter role and type do not match')
        if kind == 'switch':
            if is_generic_native:
                if len(c['choices']) < 2:
                    raise ValueError('Unsupported switch choices')
            else:
                limit = 12 if c['id']=='ir_type' else 4 if c['id'] == 'mode' else 2
                if c['id'] not in {'mode', 'sw1', 'sw2', 'ir_type'} or not 2 <= len(c['choices']) <= limit:
                    raise ValueError('Unsupported switch choices')
            numeric(c.get('default', 0), 0, len(c['choices']) - 1)
            if int(c.get('default', 0)) != c.get('default', 0):
                raise ValueError('Switch default must be an integer')
        elif kind in {'knob', 'post_level_db'}:
            if kind == 'post_level_db' and c['id'] != 'level':
                raise ValueError('Post output level must use level role')
            lo, hi = c['min'], c['max']
            bound = 1000000 if (is_native or is_loader) else 100
            numeric(lo, -bound, bound); numeric(hi, -bound, bound)
            if lo >= hi: raise ValueError('Control range has no span')
            numeric(c['default'], lo, hi)
        else:
            raise ValueError(f'Unknown control type: {kind}')
        conditioned += kind != 'post_level_db'
    if not 1 <= conditioned <= MAX_CONTROLS: raise ValueError(f'Requires 1..{MAX_CONTROLS} model controls')
    files = validate_ir_bank(root, pm) if is_ir else set()
    if is_loader:
        if manifest.get('models') or manifest.get('captures') or any(root.glob('*.nam')):
            raise ValueError('Loader Pack cannot include captures')
        if 'license' in manifest:
            files.add(asset(root, manifest['license']))
        for c in controls:
            unit = c.get('unit', '')
            if not isinstance(unit, str) or len(unit.encode('utf-8')) > 16 or (unit and c['type'] == 'switch'):
                raise ValueError('Invalid loader control unit')
    if is_native:
        if manifest.get('models') or manifest.get('captures') or any(root.glob('*.nam')):
            raise ValueError('Native DSP Pack cannot include captures')
        for c in controls:
            unit = c.get('unit', '')
            if not isinstance(unit, str) or len(unit.encode('utf-8')) > 16 or (unit and c['type'] == 'switch'):
                raise ValueError('Invalid native DSP control unit')
        module = asset(root, pm['module'])
        if module.suffix.lower() != '.dll':
            raise ValueError('Native DSP needs a Windows x64 DLL')
        files.update((module, asset(root, manifest['license'])))
    for quality in (['lite', 'full'] if engine_key == 'parametric' else []):
        path = asset(root, pm[quality]); files.add(path)
        model = read(path)
        if model.get('sample_rate') != 48000 or model['config'].get('in_channels') != 1 + conditioned:
            raise ValueError(f'{quality}: incompatible sample rate or conditioning channel count')
        if not model.get('weights') or not all(isinstance(v,(float,int)) and math.isfinite(v) for v in model['weights']):
            raise ValueError('Missing/nonfinite model weights')
    for field in ['image', 'description']:
        if field in manifest: files.add(asset(root, manifest[field]))
    if 'description' not in manifest and (root / 'Description.txt').is_file():
        files.add(asset(root, 'Description.txt'))
    visual_path = asset(root, manifest['visual']); files.add(visual_path)
    visual = read(visual_path)
    if visual.get('version') != 1: raise ValueError('Unsupported visual version')
    validate_render(visual)
    if len(visual['dimensions_mm']) != 3: raise ValueError('Requires width, height and depth')
    for value in visual['dimensions_mm']: numeric(value, 1, 1000)
    numeric(visual.get('bevel_mm',2), 0, visual['dimensions_mm'][2]/2)
    numeric(visual.get('slope_mm',0),-visual['dimensions_mm'][2]*.8,visual['dimensions_mm'][2]*.8)
    def point(p):
        if len(p) != 2: raise ValueError('Position needs two coordinates')
        for n in p: numeric(n,0,1)
    outline = visual['outline']
    if not 3 <= len(outline) <= 128: raise ValueError('Outline needs 3..128 vertices')
    for p in outline: point(p)
    crosses=[]
    for i,a in enumerate(outline):
        b,c=outline[(i+1)%len(outline)],outline[(i+2)%len(outline)]
        cross=(b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])
        if abs(cross)>1e-6: crosses.append(cross)
    if not crosses or any(v*crosses[0]<0 for v in crosses):
        raise ValueError('Outline must be a convex ordered nonzero-area polygon')
    for i,a in enumerate(outline):
        b=outline[(i+1)%len(outline)]
        if any(((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]))*crosses[0]<-1e-7 for p in outline):
            raise ValueError('Outline self-intersects or is concave')
    hardware = visual['hardware']
    ids = [h['id'] for h in hardware]
    if len(ids)!=len(set(ids)) or not set(ids)<=set(roles): raise ValueError('Invalid physical parameter binding')
    for h in hardware:
        point(h['position']);numeric(h.get('size',.2),.01,.8)
        style = h.get('style','default')
        if style not in {'default','slide','toggle','toggle3','rotary','footswitch','footswitch_brass','button','fader_v','fader_h'}:
            raise ValueError('Unknown physical control style')
        if 'fader_size' in h:
            if style not in {'fader_v', 'fader_h'}:
                raise ValueError('Fader size requires fader_v or fader_h style')
            fs = h['fader_size']
            if not isinstance(fs, list) or len(fs) != 2:
                raise ValueError('Fader size must be [width, height]')
            numeric(fs[0], .01, .8); numeric(fs[1], .01, .8)
        if 'choice_labels_printed' in h and (type(h['choice_labels_printed']) is not bool or
                style != 'rotary' or not h.get('choice_labels')):
            raise ValueError('Choice label artwork flag requires clickable rotary labels')
        if 'rotary_angles' in h or 'choice_labels' in h:
            if style!='rotary': raise ValueError('Rotary geometry requires rotary style')
            angles=h.get('rotary_angles',[225,495])
            if not isinstance(angles,list) or len(angles)!=2: raise ValueError('Expected two rotary angles')
            for a in angles: numeric(a,0,720)
            if not 0<angles[1]-angles[0]<=360: raise ValueError('Invalid rotary sweep')
            boxes=h.get('choice_labels',[])
            control=next(c for c in controls if c['id']==h['id'])
            if boxes and len(boxes)!=len(control.get('choices',[])): raise ValueError('Rotary labels must match every switch choice')
            for box in boxes:
                if not isinstance(box,list) or len(box)!=4: raise ValueError('Invalid rotary label box')
                for v in box: numeric(v,0,1)
                if box[2]<=0 or box[3]<=0 or box[0]+box[2]>1.00001 or box[1]+box[3]>1.00001: raise ValueError('Rotary label outside panel')
        if 'momentary' in h:
            if type(h['momentary']) is not bool:
                raise ValueError('Momentary flag must be boolean')
            if h['momentary'] and style not in {'footswitch', 'footswitch_brass', 'button', 'toggle', 'slide'}:
                raise ValueError('Momentary mode requires a two-state physical switch style')
        if style in {'fader_v', 'fader_h'}:
            control=next(c for c in controls if c['id']==h['id'])
            if control['type'] not in {'knob', 'post_level_db'}:
                raise ValueError('Physical fader style requires a continuous knob or level control')
        elif style != 'default':
            control=next(c for c in controls if c['id']==h['id'])
            any_choice = style in {'rotary', 'footswitch', 'footswitch_brass', 'button'}
            positions = 3 if style == 'toggle3' else 2
            if control['type'] != 'switch' or ((not any_choice or h.get('momentary', False)) and
                    ((h['id'] not in {'mode', 'sw1', 'sw2', 'ir_type'} and not ((is_native or is_loader) and h['id'].startswith('param'))) or
                     len(control['choices']) != positions)):
                raise ValueError('Physical switch style does not match the number of choices')
    has_stomp = visual.get('stomp') is not None
    if has_stomp:
        point(visual['stomp'])
    if 'stomp_hit_area' in visual:
        if not has_stomp:
            raise ValueError('Stomp hit area requires a stomp position')
        area = visual['stomp_hit_area']
        if not isinstance(area, list) or len(area) != 4:
            raise ValueError('Stomp hit area needs four numeric coordinates')
        for value in area:
            numeric(value, 0, 1)
        x, y, width, height = area
        centre_x, centre_y = visual['stomp']
        if (width <= 0 or height <= 0 or x + width > 1 or y + height > 1 or
                not (x < centre_x < x + width and y < centre_y < y + height)):
            raise ValueError('Stomp hit area must fit on the panel and contain its centre')
    if 'stomp_diameter_mm' in visual:
        if not has_stomp:
            raise ValueError('Stomp diameter requires a stomp position')
        diameter = visual['stomp_diameter_mm']
        panel_width = visual['dimensions_mm'][0]
        numeric(diameter, .02 * panel_width, .5 * panel_width)
        if not visual.get('render') or visual['render']['footswitch_style'] == 'rubber' or 'treadle_size' in visual:
            raise ValueError('Stomp diameter requires a non-rubber footswitch')
    if visual.get('led') is not None: point(visual['led'])
    if 'leds' in visual:
        leds = visual['leds']
        if not isinstance(leds, list) or len(leds) > MAX_PANEL_LEDS:
            raise ValueError(f'Panel LED array supports 0..{MAX_PANEL_LEDS} LEDs')
        for entry in leds:
            if not isinstance(entry, dict) or 'position' not in entry:
                raise ValueError('LED entry must be an object with position')
            point(entry['position'])
            if 'color' in entry:
                if not isinstance(entry['color'], str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', entry['color']):
                    raise ValueError('Expected #RRGGBB LED color')
            if 'size' in entry:
                numeric(entry['size'], .005, .15)
            bind = entry.get('bind', 'enabled')
            if not isinstance(bind, str):
                raise ValueError('LED bind must be a string')
            if bind == 'enabled':
                if 'choice' in entry:
                    raise ValueError('LED choice requires a bound switch parameter')
            else:
                control = next((c for c in controls if c['id'] == bind), None)
                if control is None:
                    raise ValueError(f'LED binds to unknown audio parameter: {bind}')
                if 'choice' in entry:
                    ch = entry['choice']
                    if type(ch) is not int or control['type'] != 'switch' or not 0 <= ch < len(control['choices']):
                        raise ValueError('LED choice out of range for bound switch')
    if 'artwork' in visual: files.add(asset(root, visual['artwork']))
    if 'hardware_artwork' in visual: files.add(asset(root, visual['hardware_artwork']))
    if 'panel_break' in visual: numeric(visual['panel_break'],.1,.6)
    if 'side_jacks' in visual:
        jacks=visual['side_jacks']
        if not isinstance(jacks,dict) or set(jacks) not in ({'y','metal'}, {'left_y','right_y','metal'}):
            raise ValueError('Side jacks need y or both left_y and right_y, plus metal')
        for side,value in jacks.items():
            if side != 'metal':
                if isinstance(value, list):
                    if len(value) > 8:
                        raise ValueError('Side jacks support at most 8 jacks per side')
                    for item in value:
                        numeric(item, .05, .95)
                else:
                    numeric(value, .05, .95)
        if jacks['metal'] not in {'nickel','brass'}: raise ValueError('Side jack metal must be nickel or brass')
    if 'treadle_size' in visual:
        if not has_stomp:
            raise ValueError('Treadle footprint requires a stomp position')
        footprint=visual['treadle_size']
        if len(footprint)!=2: raise ValueError('Treadle footprint needs width and height')
        if visual.get('render',{}).get('footswitch_style')!='rubber':
            raise ValueError('Treadle footprint requires rubber hardware family')
        for i,n in enumerate(footprint):
            numeric(n,.1,.95)
            if visual['stomp'][i]-n*.5<0 or visual['stomp'][i]+n*.5>1:
                raise ValueError('Treadle footprint exceeds the physical face')
    if 'display_slot' in visual:
        slot = visual['display_slot']
        if not isinstance(slot, list) or len(slot) != 4:
            raise ValueError('Display slot needs four numeric coordinates')
        for value in slot:
            numeric(value, 0, 1)
        if slot[2] <= 0.02 or slot[3] <= 0.02 or slot[0] + slot[2] > 1.00001 or slot[1] + slot[3] > 1.00001:
            raise ValueError('Display slot must fit on the panel')
    warnings=[]
    if visual.get('fidelity') != 'approved': warnings.append('Visual likeness is a prototype; hardware/reference sign-off required')
    if not manifest.get('asset_rights'): warnings.append('Asset provenance/redistribution status has not been recorded')
    return manifest, files, warnings

def package(root, output):
    manifest,files,warnings=validate(root)
    if output.exists(): raise ValueError('Output already exists; choose a new folder')
    output.mkdir(parents=True)
    for path in sorted(files):
        target=output/path.relative_to(root.resolve());target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(path,target)
    manifest.pop('captures',None)
    if 'parametric' in manifest: manifest['parametric'].pop('anchor_presets',None)
    if 'description' not in manifest and (output/'Description.txt').is_file():manifest['description']='Description.txt'
    (output/'pack.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    hashes={str(p.relative_to(output)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(output.rglob('*')) if p.is_file()}
    (output/'checksums.json').write_text(json.dumps(hashes,indent=2)+'\n',encoding='utf-8')
    validate(output)
    return warnings

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['validate','package'])
    parser.add_argument('folder',type=Path)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    root=args.folder.resolve()
    if args.command=='package':
        if args.output is None:parser.error('package requires --output')
        warnings=package(root,args.output.resolve())
        print(f'PASS runtime package: {args.output}')
    else:
        manifest,files,warnings=validate(root)
        print(f'PASS {manifest["id"]}: {len(files)} runtime assets')
    for warning in warnings: print(f'NOTE {warning}')

if __name__=='__main__':
    try:main()
    except (ValueError,KeyError,OSError,json.JSONDecodeError) as error:
        raise SystemExit(f'FAIL: {error}')
