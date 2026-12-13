"""Build BigSky common-control artwork and its synthetic-audio UI fixture."""
import json
import random
import shutil
from pathlib import Path
from make_panel_artwork import build
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]


def painted_clouds():
    """Authored vector brush marks, deterministic and baked into the print layer."""
    rng=random.Random(12011)
    shapes=[]
    for cx,cy,s in [(21,190,.85),(102,205,1.05),(222,201,1.30)]:
        lobes=[(-43,8,28,9),(-25,-1,28,14),(-4,-13,23,22),(20,-5,29,17),(41,6,29,11)]
        # Contiguous cool underpainting gives the brushwork a cloud silhouette.
        for lx,ly,rx,ry in lobes:
            x=cx+lx*s;y=cy+ly*s;w=rx*s;h=ry*s
            d=(f'M{x-w:.2f} {y+h*.25:.2f} '
               f'C{x-w*1.1:.2f} {y-h:.2f} {x+w*.6:.2f} {y-h*1.25:.2f} {x+w:.2f} {y:.2f} '
               f'C{x+w*1.15:.2f} {y+h:.2f} {x-w*.7:.2f} {y+h:.2f} {x-w:.2f} {y+h*.25:.2f} Z')
            shapes.append(dict(tag='path',d=d,fill='#7F9DAD',opacity=.76))
        for lx,ly,rx,ry in lobes:
            # Broken, overlapping curved strokes retain the underpainting between marks.
            for j in range(130):
                u=rng.uniform(-1,1);v=rng.uniform(-.9,.9)
                if u*u+v*v>1: continue
                x=cx+(lx+u*rx)*s;y=cy+(ly+v*ry)*s
                length=rng.uniform(3,13)*s;thickness=rng.uniform(.5,2.1)*s
                colors=['#467D91','#7099A5','#99ACB2','#BEC6C2','#DBD7C2','#F0E5CB']
                light=max(0,min(5,int((1-v)*2.6+rng.uniform(-1,1))))
                d=f'M{x-length/2:.2f} {y:.2f} q{length*.45:.2f} {-thickness*.35:.2f} {length:.2f} {-thickness*.2:.2f}'
                shapes.append(dict(tag='path',d=d,fill='none',stroke=colors[light],
                                   **{'stroke-width':round(thickness,2),'stroke-linecap':'round','opacity':round(rng.uniform(.18,.48),2)}))
    return shapes


def main():
    folder = ROOT/'Pedal Pack/BigSky'
    (folder/'visual').mkdir(exist_ok=True)
    (folder/'authoring').mkdir(exist_ok=True)
    types = ['BLOOM','CLOUD','CHORALE','SHIMMER','MAGNETO','NONLINEAR','REFLECTIONS','ROOM','HALL','PLATE','SPRING','SWELL']
    height=300*121/172
    # Same clockwise order and pointer directions as the supplied front photograph.
    positions=[(61,25,30),(91,25,30),(118,40,40),(126,62,40),(127,85,40),(119,107,46),
               (98,127,54),(57,127,28),(30,107,26),(25,85,28),(25,62,34),(33,40,30)]
    boxes=[[(x-w/2)/300,(y-5)/height,w/300,10/height] for x,y,w in positions]
    hardware = [dict(id='gain',label='DECAY',position=[.57,.145],size=.115),
                dict(id='aux1',label='PRE-DELAY',position=[.74,.145],size=.115),
                dict(id='mix',label='MIX',position=[.91,.145],size=.115),
                dict(id='ir_type',label='TYPE',position=[.25,77/height],size=.17,style='rotary',
                     rotary_angles=[345,675],choice_labels=boxes),
                dict(id='tone',label='TONE',position=[.60,.39],size=.12),
                dict(id='aux2',label='MOD',position=[.85,.39],size=.12)]
    visual = dict(version=1,fidelity='prototype',dimensions_mm=[172,121,45],bevel_mm=1.5,
                  outline=[[.02,0],[.98,0],[1,.02],[1,.98],[.98,1],[.02,1],[0,.98],[0,.02]],
                  hardware=hardware,stomp=[.13,.82],led=[.13,.71],artwork='visual/artwork.svg',
                  render=dict(finish='sparkle',edge='rounded',labels='artwork',knob_style='smooth',
                              footswitch_style='chrome',body_top='#2285A5',body_bottom='#12506B',silk='#E1ECE4',
                              knob_cap='#21272D',knob_skirt='#101820',pointer='#E7EBEC',grain=.18,seed=12011,
                              footswitch_size=.13,led_color='#B7DD46'))
    texts=[]
    for h in hardware:
        x,y=h['position']
        offset=34 if h['id']=='ir_type' else 24
        texts.append(dict(text=h['label'],font='label',box=[x*300-22,y*height+offset,44,5.2],fill='#E1ECE4'))
    texts += [dict(text='strymon.',font='label',box=[174,120,62,8],fill='#E1ECE4'),
              dict(text='BigSky',font='brand',box=[151,132,111,26],fill='#E1ECE4'),
              dict(text='A',font='label',box=[48,148,7,6],fill='#E1ECE4')]
    recipe=dict(canvas=[300,height],texts=texts,shapes=painted_clouds())
    fonts=dict(label=TTFont('C:/Windows/Fonts/arialbd.ttf'),brand=TTFont('C:/Windows/Fonts/arialbi.ttf'))
    (folder/'authoring/panel.json').write_text(json.dumps(recipe,indent=2)+'\n',encoding='utf-8')
    (folder/'visual/visual.json').write_text(json.dumps(visual,indent=2)+'\n',encoding='utf-8')
    (folder/'visual/artwork.svg').write_text(build(recipe,fonts),encoding='utf-8')
    (folder/'authoring/README.md').write_text(
        '# BigSky 通用控件外观原型\n\n依据本目录正对俯视图制作，严格俯视，尺寸为比例估计，尚未实测。'
        '只声明 DECAY、PRE-DELAY、MIX、TYPE、TONE、MOD 与主旁路。'
        'VALUE、PARAM 1/2、预设/Bank 踏钉未实现，不作为可操作硬件显示。'
        'Magneto/Nonlinear 的同一通用次旋钮实际为 Feedback；Reflections 的 Tone 实际为 Damping。\n\n'
        '视觉 fidelity=prototype；12 类型标签按原宿主索引绑定，顺时针位置依据正对俯视图。'
        '云朵为固定种子的多层矢量笔触装饰，烘焙至印刷层，无运行时随机绘制。'
        'build/bigsky-ui-fixture 是纯合成 FIR 的界面测试包，不是 BigSky 音频。\n',encoding='utf-8')
    fixture=ROOT/'build/bigsky-ui-fixture'
    shutil.copytree(ROOT/'build/ir-host-fixture/ir',fixture/'ir',dirs_exist_ok=True)
    shutil.copytree(folder/'visual',fixture/'visual',dirs_exist_ok=True)
    controls=[dict(id='gain',name='Decay',type='knob',min=0,max=1,default=.5),
              dict(id='aux1',name='Pre-Delay / Feedback',type='knob',min=0,max=1,default=0),
              dict(id='tone',name='Tone / Damping',type='knob',min=0,max=1,default=.5),
              dict(id='aux2',name='Mod',type='knob',min=0,max=1,default=0),
              dict(id='mix',name='Mix',type='knob',min=0,max=100,default=30),
              dict(id='ir_type',name='Type',type='switch',choices=types,default=8)]
    pack=dict(schema_version=1,pack_version='0.1.0',id='bigsky-ui-fixture',name='BigSky UI Test (Synthetic Audio)',
              manufacturer='Strymon',effect_types=['Reverb'],visual='visual/visual.json',
              ir=dict(version=1,sample_rate=48000,bank='ir/bank.json',controls=controls))
    (fixture/'pack.json').write_text(json.dumps(pack,indent=2)+'\n',encoding='utf-8')
    print(fixture)


if __name__=='__main__': main()
