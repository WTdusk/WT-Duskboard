"""Author, stage, and optionally install the BBD-60 Chorus panel."""
import argparse, hashlib, json, math, random, shutil, subprocess, sys
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw, ImageFont

DEV = Path(__file__).resolve().parent
ROOT = DEV.parents[1]
LIBRARY = ROOT / "Pedal Pack"
LEGACY = LIBRARY / "BBD-60 Chorus"
PREVIEW = ROOT / "build/previews/bbd-60-chorus"
CANDIDATE = PREVIEW / "candidate"
HOST = ROOT / "build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe"
FONT = Path("C:/Windows/Fonts/GOTHICB.TTF")
DLL = Path("runtime/windows-x64/RolandChorus.dll")
DLL_SHA = "8232da144bb8b731214ac35498ecb7cbcafa15f81f8ee9a2cfa3dbd294d1a9b4"
DIMENSIONS = [112, 94, 35]; W, H = 300.0, 300.0 * 94 / 112
INK_WHITE, INK_CYAN = "#dfe8ee", "#38b6d4"; REG_X, REG_Y = .42, -.28; SEED = 6042
HARDWARE = [dict(id="sw1", label="I", style="button", position=[.34,.405], size=.165),
            dict(id="sw2", label="II", style="button", position=[.66,.405], size=.165)]
LEDS = [dict(position=[.34,.285], size=.028, color="#42e0f5", bind="sw1"),
        dict(position=[.66,.285], size=.028, color="#42e0f5", bind="sw2"),
        dict(position=[.50,.660], size=.030, color="#ff5240", bind="enabled")]
STOMP = [.50,.800]; STOMP_MM = 14.0

DESCRIPTION = '''BBD-60 Chorus — Independent DSP Model by Pedal Lab Factory

Modeled after / inspired by the circuit topology and sonic character of the Roland Juno-60 Chorus.
This pack is an independent, non-official software implementation with original artwork and DSP code.
It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.

说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 Roland Juno-60 Chorus，采用原创名称与面板设计，与原硬件厂商无任何官方关联或授权关系。
Offline SPICE calibration summary retained from the original preview. Analog filtering and reduced BBD timing were calibrated against SPICE, with the independent holdout set reserved for acceptance.
'''
LICENSE = '''BBD-60 Chorus
Copyright (c) 2026 Pedal Lab Factory

Independent circuit DSP implementation and original two-spot-color vector screenprint artwork by Pedal Lab Factory.
Roland Juno-60 identifies the hardware reference descriptively. Third-party product names and marks belong to their respective owners.
This independent software implementation has no affiliation, endorsement or sponsorship from the original hardware manufacturer.
'''

def write_json(path, data): path.write_text(json.dumps(data, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
def run(label, *args):
    cmd=[str(a) for a in args]; print(label+": "+subprocess.list2cmdline(cmd), flush=True)
    r=subprocess.run(cmd, check=False); print(label+f": exit {r.returncode}", flush=True); r.check_returncode()
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def checksums(root): return {p.relative_to(root).as_posix(): digest(p) for p in sorted(root.rglob('*')) if p.is_file() and p.name != 'checksums.json'}
def outline():
    r=5.; pts=[]
    for cx,cy,start in ((112-r,r,-90),(112-r,94-r,0),(r,94-r,90),(r,r,180)):
        for i in range(17):
            a=math.radians(start+i*90/16); pts.append([round((cx+r*math.cos(a))/112,9),round((cy+r*math.sin(a))/94,9)])
    return pts
def spot(x,y,ink): return (x+REG_X,y+REG_Y) if ink==INK_CYAN else (x,y)
def path(ink, commands, **attrs):
    d=[]
    for cmd, *pts in commands:
        q=' '.join(f'{a:.4f} {b:.4f}' for a,b in (spot(*p,ink) for p in pts)); d.append(cmd+((' '+q) if q else ''))
    result = dict(tag='path', d=' '.join(d), fill=ink)
    result.update(attrs)
    return result
def layout():
    texts=[]
    def text(t,x,y,w,h,ink=INK_WHITE,tracking=.12,align=None):
        d=dict(text=t,font='gothic',box=[x+(0 if align=='left' else -w/2),y-h/2,w,h],fill=ink,tracking=tracking*1000)
        if align: d['align']=align
        texts.append(d)
    text('BBD-60',24,27,110,17,tracking=.02,align='left'); text('CHORUS',24,42,76,7.5,INK_CYAN,.24,'left')
    text('I',102,137,12,11); text('II',198,137,16,11)
    text('I + II',150,139,34,7.5,INK_CYAN,.12)
    shapes=[]
    # Stepped bucket-brigade waveform and quadrature LFO motif.
    n=12; x0,x1=180,276; span=x1-x0; samples=[]
    for i in range(n):
        x=x0+i*span/n; y=32+8*math.sin(i/(n-1)*math.pi*2*1.15+.7); samples.append((x,y))
    stepped=[('M',(x0,samples[0][1]))]
    for i,(x,y) in enumerate(samples):
        right=x0+(i+1)*span/n; stepped.extend([('L',(right,y))])
        if i+1<n: stepped.append(('L',(right,samples[i+1][1])))
    shapes.append(path(INK_CYAN, stepped, stroke=INK_CYAN, **{'stroke-width':'1.5','stroke-linejoin':'round','fill':'none'}))
    sine=[]
    for i in range(49):
        x=182+i*94/48; y=32+8*math.sin((x-182)/94*math.pi*2+.7); sine.append(('M' if i==0 else 'L',(x,y)))
    shapes.append(path(INK_WHITE,sine,stroke=INK_WHITE,**{'stroke-width':'1.3','stroke-linecap':'round','fill':'none'}))
    shapes += [path(INK_CYAN,[('M',(118,139)),('L',(128,139))],stroke=INK_CYAN,**{'stroke-width':'0.8','fill':'none'}),path(INK_CYAN,[('M',(172,139)),('L',(182,139))],stroke=INK_CYAN,**{'stroke-width':'0.8','fill':'none'})]
    return texts,shapes
def bezel():
    grads=[dict(tag='radialGradient',id='shadow',stops=[(0,'#10151b',.45),(1,'#10151b',0)]),dict(tag='linearGradient',id='metal',x1='17%',y1='5%',x2='74%',y2='96%',stops=[(0,'#6a7480',1),(.35,'#4b5561',1),(.6,'#343d48',1),(1,'#222933',1)]),dict(tag='linearGradient',id='recess',x1='16%',y1='8%',x2='75%',y2='93%',stops=[(0,'#141920',1),(.6,'#0e1218',1),(1,'#0b0e13',1)])]
    def ring(g,x,y,r,ri):
        c=lambda a,s: f'M {x-r:.3f} {y:.3f} A {r} {r} 0 1 {s} {x+r:.3f} {y:.3f} A {r} {r} 0 1 {s} {x-r:.3f} {y:.3f} Z'
        ci=lambda a,s: f'M {x-ri:.3f} {y:.3f} A {ri} {ri} 0 1 {s} {x+ri:.3f} {y:.3f} A {ri} {ri} 0 1 {s} {x-ri:.3f} {y:.3f} Z'
        return dict(tag='path',fill=f'url(#{g})',d=c(0,1)+' '+ci(0,0))
    shapes=[]
    for led in LEDS:
        px, py = led['position']
        x,y=px*W,py*H; main = led['bind']=='enabled'; outer,recess,inner=(6.0,4.1,3.2) if main else (5.6,3.8,3.0); shapes += [ring('shadow',x+1.3*.75,y+2.8*.75,outer+2.3,inner+1.2),ring('metal',x,y,outer,recess),ring('recess',x,y,recess,inner)]
    return dict(canvas=[W,H],gradients=grads,shapes=shapes)
def metadata():
    raw=(LEGACY/'pack.json').read_bytes(); m=json.loads(raw); native=m['native']; assert m['id']=='roland-juno60-chorus-circuit' and native['module']==DLL.as_posix()
    m.update(pack_version='0.1.2',name='BBD-60 Chorus',manufacturer='Pedal Lab Factory',effect_types=['Chorus','Modulation'],asset_rights={'engine':'Independent circuit DSP by Pedal Lab Factory.','panel':'Original two-spot-color vector screenprint artwork by Pedal Lab Factory.'})
    key=b'"native": '; start=raw.index(key)+len(key); tail=raw[start:].decode(); _,end=json.JSONDecoder().raw_decode(tail); native_bytes=tail[:end].encode()
    m.pop('native'); prefix=json.dumps(m,indent=2,ensure_ascii=False).encode()[:-2]
    return prefix+b',\n  "native": '+native_bytes+b'\n}\n'
def clearance_check(texts):
    # Authoring-space footprints, including the mandatory 14 u inner bevel margin.
    for item in texts:
        x,y,w,h=item['box'];
        if x < 14 or y < 14 or x+w > W-14 or y+h > H-14: raise ValueError(f"Silkscreen outside safe bevel margin: {item['text']}")
    for led in LEDS:
        x,y=led['position'][0]*W,led['position'][1]*H
        if min(x,y,W-x,H-y) < 14: raise ValueError('LED violates inner bevel margin')
    for hw in HARDWARE:
        x,y=hw['position'][0]*W,hw['position'][1]*H
        if min(x,y,W-x,H-y) < 14: raise ValueError(f"Hardware violates inner bevel margin: {hw['id']}")
    sx,sy=STOMP[0]*W,STOMP[1]*H
    if min(sx,sy,W-sx,H-sy) < 14: raise ValueError('Footswitch violates inner bevel margin')
    print('PASS clearance checks: silkscreen, LEDs, pushbuttons, footswitch and 14 u inner margin', flush=True)
def build_candidate(cand,work):
    texts,shapes=layout(); clearance_check(texts); (cand/'visual').mkdir(parents=True); (cand/DLL).parent.mkdir(parents=True)
    for name,recipe in [('artwork',dict(canvas=[W,H],shapes=shapes,texts=texts)),('bezel',bezel())]:
        f=work/(name+'.json'); write_json(f,recipe); run('Outlined SVG',sys.executable,ROOT/'tools/make_panel_artwork.py',f,'--font',f'gothic={FONT}','--output',cand/'visual'/(name+'.svg'))
    visual=dict(version=1,fidelity='prototype',dimensions_mm=DIMENSIONS,bevel_mm=2.8,outline=outline(),hardware=HARDWARE,leds=LEDS,artwork='visual/artwork.svg',hardware_artwork='visual/bezel.svg',stomp=STOMP,stomp_diameter_mm=STOMP_MM,side_jacks={'y':.40,'metal':'nickel'},render=dict(finish='powder',edge='cast',labels='artwork',knob_style='smooth',footswitch_style='chrome',footswitch_size=.125,body_top='#262c36',body_bottom='#1e242d',silk=INK_WHITE,knob_cap='#303640',knob_skirt='#161a20',pointer=INK_WHITE,led_color='#ff5240',grain=.085,seed=SEED))
    write_json(cand/'visual/visual.json',visual); (cand/'pack.json').write_bytes(metadata()); shutil.copyfile(LEGACY/DLL,cand/DLL); (cand/'Description.txt').write_text(DESCRIPTION,encoding='utf-8'); (cand/'LICENSE').write_text(LICENSE,encoding='utf-8'); shutil.copyfile(LEGACY/'thumbnail.png',cand/'thumbnail.png')
def front(p):
    with Image.open(p) as im: r=im.convert('RGBA')
    box=r.getchannel('A').getbbox(); return r.crop(box) if box else r
def thumb(cand,snap):
    face=front(snap); face.thumbnail((256,218),Image.Resampling.LANCZOS); tile=Image.new('RGBA',(256,218)); tile.alpha_composite(face,((256-face.width)//2,(218-face.height)//2)); tile.save(cand/'thumbnail.png')
def board(size):
    rng=random.Random(SEED); im=Image.new('RGBA',size); d=ImageDraw.Draw(im)
    for x in range(size[0]):
        tone=5*math.sin(.093*x)+4*math.cos(x*.017)-8*(math.sin(x*.49)**10); d.line((x,0,x,size[1]),fill=(round(95+tone),round(68+tone),round(49+tone),255))
    return im
def compose(work):
    before,after=front(work/'before/front-2x.png'),front(work/'panel/front-2x.png'); font=ImageFont.truetype(str(FONT),22)
    w=max(before.width,after.width)+64; out=board((w*2, max(before.height,after.height)+96)); d=ImageDraw.Draw(out)
    for i,(label,img) in enumerate((('Legacy',before),('BBD-60 Chorus',after))): x=i*w+w//2; d.text((x,32),label,anchor='mm',font=font,fill=(248,242,230)); out.alpha_composite(img,(x-img.width//2,64))
    out.save(work/'before-after.png'); b=board(after.size); b.alpha_composite(after); b.save(work/'board-2x.png')
    crops=[after.crop((0,0,after.width,after.height//3)),after.crop((0,after.height//3,after.width,after.height*2//3)),after.crop((0,after.height*2//3,after.width,after.height))]; tile=board((after.width+64,sum(c.height for c in crops)+len(crops)*64+32)); d=ImageDraw.Draw(tile)
    y=64
    for label,c in zip(('Header and BBD wave','Buttons, LEDs and I + II','Bypass, footswitch and signature'),crops): d.text((32,y-32),label,font=font,fill=(248,242,230)); tile.alpha_composite(c,(32,y)); y+=c.height+64
    tile.save(work/'details.png')
def stage():
    PREVIEW.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix='bbd-',dir=PREVIEW) as td:
        w=Path(td); c=w/'candidate'; build_candidate(c,w); run('Pack validation',sys.executable,ROOT/'tools/pack_tool.py','validate',c); assert digest(c/DLL)==DLL_SHA; run('Legacy panel',HOST,'--panel',LEGACY,w/'before'); run('Candidate panel',HOST,'--panel',c,w/'panel'); thumb(c,w/'panel/front-2x.png'); (c/'checksums.json').write_text(json.dumps(checksums(c),indent=2)+"\n"); run('Pack validation',sys.executable,ROOT/'tools/pack_tool.py','validate',c); compose(w)
        for name in ('candidate','before','panel','before-after.png','board-2x.png','details.png'):
            dst=PREVIEW/name
            if dst.exists(): shutil.rmtree(dst) if dst.is_dir() else dst.unlink()
            shutil.copytree(w/name,dst) if (w/name).is_dir() else shutil.copyfile(w/name,dst)
    print(f'Staged {CANDIDATE}')
if __name__=='__main__': stage()
