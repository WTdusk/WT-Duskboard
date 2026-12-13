"""Publish one decimal-version release and retain only the final build of each 0.1 band."""
import argparse
import ctypes
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys

PROJECT = Path(__file__).resolve().parents[1]
RELEASE_PREFIX = 'WT-Duskboard'
RELEASE_NAME = re.compile(r'(?:WT-Duskboard|Pedal-Lab)-(\d+\.\d+(?:\.\d+)?)$')

def version_ticks(value):
    parts = str(value).split('.')
    if len(parts) == 3:  # One-time migration of the former 0.5.1-style names.
        if not all(p.isdigit() for p in parts): raise ValueError('Invalid legacy version')
        major, minor, patch = map(int, parts)
        if minor <= 9 and patch <= 9: return major*100 + minor*10 + patch
        if minor <= 99 and patch == 0: return major*100 + minor
        raise ValueError('Legacy version cannot be mapped to hundredths')
    if not re.fullmatch(r'\d+\.\d{1,2}', str(value)): raise ValueError('Use a decimal version such as 0.52')
    return int(Decimal(value)*100)

def version_string(ticks):
    return f'{ticks//100}.{ticks%100:02d}'

def known_releases(root):
    if not root.exists(): return []
    records=[]
    for path in root.iterdir():
        match=RELEASE_NAME.fullmatch(path.name)
        if match and path.is_dir(): records.append((path,version_ticks(match[1])))
    return records

def retention_plan(root,current):
    ticks=version_ticks(current)
    records=known_releases(root)
    if any(n>ticks for _,n in records): raise ValueError('Refusing to publish below an existing newer release')
    current_path=root/f'{RELEASE_PREFIX}-{version_string(ticks)}'
    if not any(p==current_path for p,_ in records):records.append((current_path,ticks))
    winners={}
    for path,n in records:
        key=(n,path==current_path,path.name==f'{RELEASE_PREFIX}-{version_string(n)}')
        if n//10 not in winners or key>winners[n//10][0]:winners[n//10]=(key,path)
    keep={v[1] for v in winners.values()}
    return sorted(keep),sorted(p for p,_ in records if p not in keep)

def contained(root,target):
    root=root.resolve();resolved=target.resolve()
    if resolved==root or not resolved.is_relative_to(root):raise ValueError(f'Path leaves release root: {target}')
    if target.is_symlink() or (hasattr(target,'is_junction') and target.is_junction()):raise ValueError('Linked release directory is not allowed')
    return resolved

def checked_remove(root,target):
    contained(root,target)
    pending=[target]
    while pending:
        directory=pending.pop()
        for child in directory.iterdir():
            contained(root,child)
            if child.is_dir():pending.append(child)
    shutil.rmtree(target)

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def verify_replaceable(folder):
    # Detect mapped VSTs/executables before staging or removing any old assets.
    if os.name!='nt' or not folder.exists(): return
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    api.CreateFileW.restype=ctypes.c_void_p
    api.CreateFileW.argtypes=[ctypes.c_wchar_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p]
    api.CloseHandle.argtypes=[ctypes.c_void_p]
    for file in folder.rglob('*'):
        if not file.is_file(): continue
        handle=api.CreateFileW(str(file.resolve()),0x40000000,7,None,3,0x80,None)
        if handle==ctypes.c_void_p(-1).value:
            raise OSError(f'Close the application using this release before replacing: {file}')
        api.CloseHandle(handle)

def verify_release(folder,current):
    manifest=json.loads((folder/'release.json').read_text(encoding='utf-8-sig'))
    if manifest.get('validated') is not True or manifest.get('version')!=current:raise ValueError('Current release has not been validated')
    if not manifest.get('files'):raise ValueError('Release hash list is empty')
    for relative,expected in manifest['files'].items():
        path=folder/relative;contained(folder,path)
        if not path.is_file() or digest(path)!=expected:raise ValueError(f'Release hash mismatch: {relative}')

def cleanup(root,current):
    root=root.resolve();folder=root/f'{RELEASE_PREFIX}-{current}'
    contained(root,folder);verify_release(folder,current)
    keep,remove=retention_plan(root,current)
    # Validate every candidate before deleting any of them.
    for path in remove:
        contained(root,path)
        if not RELEASE_NAME.fullmatch(path.name):raise ValueError('Unrecognized release directory')
        pending=[path]
        while pending:
            for child in pending.pop().iterdir():
                contained(root,child)
                if child.is_dir():pending.append(child)
    for path in remove:checked_remove(root,path)
    return keep,remove

def verify_exe_version(path,current):
    if os.name!='nt':return
    api=ctypes.windll.version
    length=api.GetFileVersionInfoSizeW(str(path),None)
    if not length:raise ValueError('Standalone has no version resource')
    buffer=ctypes.create_string_buffer(length)
    if not api.GetFileVersionInfoW(str(path),0,length,buffer):raise ValueError('Cannot read standalone version')
    pointer=ctypes.c_void_p();size=ctypes.c_uint()
    if not api.VerQueryValueW(buffer,'\\',ctypes.byref(pointer),ctypes.byref(size)):raise ValueError('Invalid standalone version resource')
    values=ctypes.cast(pointer,ctypes.POINTER(ctypes.c_uint32))
    actual=(values[2]>>16,values[2]&65535,values[3]>>16)
    n=version_ticks(current);expected=(n//100,n%100,0)
    if actual!=expected:raise ValueError(f'Standalone version is {actual}; expected {expected}')

def vst_version(text):
    # Steinberg's generated moduleinfo accepts trailing commas, unlike strict JSON.
    match=re.search(r'(?m)^\s*"Version"\s*:\s*"([0-9.]+)"',text)
    if not match:raise ValueError('VST3 version metadata is missing')
    return match[1]

def publish(project,standalone,replace_existing=False,candidate=False):
    from pack_tool import package,validate
    project=project.resolve();root=project/'release'
    config=json.loads((project/'version.json').read_text(encoding='utf-8-sig'))
    current=config['version'];ticks=version_ticks(current)
    if current!=version_string(ticks):raise ValueError('version.json must use two decimal places')
    if config.get('increment')!='0.01' or config.get('archive_interval')!='0.10':raise ValueError('Version policy must be 0.01 / 0.10')
    previous=known_releases(root)
    prior=[record for record in previous if record[1] != ticks] if replace_existing or candidate else previous
    if prior:
        latest=max(n for _,n in prior)
        if ((replace_existing or candidate) and latest > ticks-1) or (not (replace_existing or candidate) and latest != ticks-1):
            raise ValueError('New release must increment the latest by exactly 0.01')
    final=root/(f'{RELEASE_PREFIX}-{current}-review' if candidate else f'{RELEASE_PREFIX}-{current}')
    stage=root/f'.staging-{current}'
    if stage.exists() or (final.exists() and not replace_existing):
        raise ValueError('Release or staging directory already exists')
    if replace_existing: verify_replaceable(final)
    vst=project/'build/PedalLab_artefacts/Release/VST3/WT Duskboard.vst3'
    metadata=(vst/'Contents/Resources/moduleinfo.json').read_text(encoding='utf-8-sig')
    if vst_version(metadata)!=current:raise ValueError('VST3 metadata does not match version.json')
    standalone=standalone.resolve();verify_exe_version(standalone,current)
    ctest=project/f'build/ctest-{current}.log'
    if '100% tests passed' not in ctest.read_text(encoding='utf-8-sig',errors='replace'):raise ValueError('Current CTest must pass before publishing')
    root.mkdir(exist_ok=True);contained(root,stage);stage.mkdir()
    try:
        shutil.copytree(vst,stage/'VST3/WT Duskboard.vst3')
        (stage/'Standalone').mkdir();shutil.copy2(standalone,stage/'Standalone/WT Duskboard.exe')
        for manifest in sorted((project/'Pedal Pack').glob('*/pack.json')):
            metadata,_,_=validate(manifest.parent)
            package(manifest.parent.resolve(),stage/'Pedal Pack'/metadata['id'])
        shutil.copytree(project/'docs',stage/'docs')
        notes=sorted((project/'docs').glob(f'{current}*.md'))
        note_link=f'[本版进度](docs/{notes[0].name})' if notes else '进度记录位于 docs 目录。'
        readme=f"""# WT Duskboard {current} 试用

运行 `Standalone/WT Duskboard.exe`，或将 `VST3` 加入 DAW 搜索目录，确认界面版本为 {current}。

- 本包自带 `Pedal Pack` 运行库，不含原始 NAM 快照。可在 `Settings → Library` 选择目录，该选择由所有实例和工程共用。
- Library 卡片和快速添加菜单显示构建类型（Sampled、IR、DSP Model），可区分同一型号的不同构建。
- 从库拖入线路间隙创建；拖到已有节点上高亮后松开替换。已有节点拖动中只提示目标间隙，松手后一次提交插入排序。
- 点击 Routing 打开自由路由；端口拖线、选择线缆断开，工具栏或 Library 创建 Splitter / Mixer / Mono Sum。画布空白处拖入可创建未连接单块。
- 画布节点可快捷调参，选中后在木质区域操作完整单块。切回 Pedalboard 只处理第一条通向主输出的完整路径，切回 Routing 恢复所有分支。
- 仅一个主 Output，IN 1–4 可同时连接并等增益相加；需要调节支路音量时使用 Mixer。旧工程的附加输出自动合并到主 Output 对应输入。
- 单块板 Ctrl＋滚轮缩放；普通滚轮继续调参。上方 − / 百分比 / ＋ / Fit 可调节或适配全板。
- 线路插入仅命中连线中央窄间隙；拖离即取消。
- 右键小菜单提供 Bypass、Delete、Initialize；仅采样单块另有 Quality → Lite / Full。画布支持左键框选后整组拖动及批量操作；Esc 取消拖动。
- 顶栏 Clear board / Clear canvas 分别清空当前板子线路或完整画布；Library 支持搜索、类别过滤与厂商/类型文件夹。Tools 仅可添加到画布。
- 顶栏 Undo / Redo 支持撤销完整编辑操作，快捷键 Ctrl+Z / Ctrl+Shift+Z / Ctrl+Y。Presets... 可保存或加载整板 .pedalboard 文件，缺包时保留当前板子。
- 版本每次增加 0.01；同一 0.10 区间只保留最新交付，跨区间保留上一段最终版。

{note_link} · [版本与保留规则](docs/版本与交付规则.md)

预览位于 previews，验证日志位于 checks。外观仍按 prototype 逐款精修，本包的 DAW 复测状态以本版进度为准。
"""
        (stage/'README.md').write_text(readme,encoding='utf-8')
        for p,n in sorted(previous,key=lambda record:record[1],reverse=True):
            if (p/'licenses').is_dir():shutil.copytree(p/'licenses',stage/'licenses');break
        if not (stage/'licenses').exists():raise ValueError('Dependency license folder is missing')
        (stage/'checks').mkdir()
        for name in [f'ctest-{current}.log',f'host-library-{current}.log',f'build-{current}.log',f'build-{current}-standalone.log',f'release-policy-{current}.log',f'visual-{current}.log',f'runtime-{current}.log',f'pack-format-{current}.log',f'audio-contract-{current}.json',f'routing-{current}.log',f'workspace-{current}.log',f'performance-{current}.json',f'stability-{current}.log',f'performance-comparison-{current}.json',f'host-performance-comparison-{current}.json',f'optimization-{current}.log',f'engine-profile-{current}.json',f'editor-profile-{current}.json']:
            source=project/'build'/name
            if source.exists():shutil.copy2(source,stage/'checks'/name)
        if (project/'build/previews-tests').is_dir():shutil.copytree(project/'build/previews-tests',stage/'previews')
        for source in sorted((project/'build').glob('bigsky-review-*.log')):
            shutil.copy2(source,stage/'checks'/source.name)
        review=project/'build/bigsky-review-performance/comparison.json'
        if review.is_file():shutil.copy2(review,stage/'checks/bigsky-review-performance.json')
        model_previews=project/f'build/previews-{current}/library'
        if model_previews.is_dir():shutil.copytree(model_previews,stage/'previews/library')
        files={p.relative_to(stage).as_posix():digest(p) for p in sorted(stage.rglob('*')) if p.is_file()}
        (stage/'release.json').write_text(json.dumps({'version':current,'validated':True,'policy':'keep final release per 0.10 band','files':files},indent=2)+'\n',encoding='utf-8')
        verify_release(stage,current)
        if final.exists():
            verify_replaceable(final)
            checked_remove(root,final)
        contained(root,final);stage.rename(final)
    except Exception:
        if stage.exists():checked_remove(root,stage)
        raise
    if candidate:
        print(f'PASS verified same-version review package: {final}')
        return
    keep,removed=cleanup(root,current)
    print(f'PASS release {current}: artifacts, model packs and hashes verified')
    print('Retained: '+', '.join(p.name for p in keep))
    print('Removed superseded builds: '+', '.join(p.name for p in removed))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['plan','publish','bump'])
    parser.add_argument('--standalone',type=Path)
    parser.add_argument('--replace-existing',action='store_true',
                        help='Replace the current same-version release after validation')
    parser.add_argument('--candidate',action='store_true',help='Create a verified same-version review folder without replacing an occupied release')
    args=parser.parse_args()
    config_path=PROJECT/'version.json';config=json.loads(config_path.read_text(encoding='utf-8-sig'))
    current=config['version']
    if args.command=='plan':
        keep,remove=retention_plan(PROJECT/'release',current)
        print(json.dumps({'keep':[p.name for p in keep],'remove_after_validated_publish':[p.name for p in remove]},indent=2))
    elif args.command=='bump':
        config['version']=version_string(version_ticks(current)+1)
        config_path.write_text(json.dumps(config,indent=2)+'\n',encoding='utf-8');print(config['version'])
    else:
        standalone=args.standalone or PROJECT/'build/PedalLab_artefacts/Release/Standalone/WT Duskboard.exe'
        publish(PROJECT,standalone,args.replace_existing,args.candidate)

if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,InvalidOperation) as error:raise SystemExit(f'FAIL: {error}')
