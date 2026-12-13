"""Lossless BigSky capture archive/restore and reviewed NAM audio-cache cleanup."""
import argparse
import hashlib
import json
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / 'build/bigsky-matrix-capture'
ARCHIVE = ROOT / 'archives/bigsky-matrix-capture.zip'
CHUNK = 1024 * 1024


def digest(stream):
    return hashlib.file_digest(stream, 'sha256').hexdigest()


def checked(path):
    # Reject junctions, symlinks and paths outside this project before deletion.
    if path.resolve() != path or not path.is_relative_to(ROOT):
        raise ValueError('Redirected/outside path: ' + str(path))
    return path


def receipt(label, data):
    folder = ROOT / 'docs/maintenance'
    folder.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    p = folder / f'{label}-{stamp}.json'
    p.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    print('Receipt:', p, flush=True)


def verify(z):
    rows = json.loads(z.read('_archive_manifest.json'))['files']
    if set(z.namelist()) != {r['file'] for r in rows} | {'_archive_manifest.json'}:
        raise ValueError('Archive entries differ from manifest')
    for row in rows:
        name = row['file']
        if Path(name).name != name or '/' in name or '\\' in name or ':' in name:
            raise ValueError('Unsafe archive entry')
        with z.open(name) as stream:
            if digest(stream) != row['sha256'] or z.getinfo(name).file_size != row['bytes']:
                raise ValueError('Archive verification failed: ' + name)
    return rows


def archive(apply):
    checked(CAPTURE)
    paths = [checked(p) for p in sorted(CAPTURE.iterdir()) if p.suffix in ('.wav', '.json')]
    if not any(p.suffix == '.wav' for p in paths):
        print('No expanded capture WAVs to archive'); return
    print('Capture bytes:', sum(p.stat().st_size for p in paths), flush=True)
    if not apply: return
    if ARCHIVE.exists(): raise ValueError('Archive already exists; verify/restore it first')
    ARCHIVE.parent.mkdir(exist_ok=True)
    checked(ARCHIVE.parent)
    temporary = ARCHIVE.with_suffix('.partial.zip')
    if temporary.exists(): raise ValueError('Partial archive exists; inspect before retrying')
    rows = []
    with zipfile.ZipFile(temporary, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
        for i, p in enumerate(paths):
            with p.open('rb') as stream: sha = digest(stream)
            row = dict(file=p.name, bytes=p.stat().st_size, sha256=sha)
            z.write(p, p.name)
            rows.append(row)
            if i % 24 == 0: print('Archived', i + 1, '/', len(paths), flush=True)
        z.writestr('_archive_manifest.json', json.dumps(dict(files=rows), indent=2))
    print('Verifying every archived byte...', flush=True)
    with zipfile.ZipFile(temporary) as z: verify(z)
    # Confirm source remained unchanged during compression before deleting any WAV.
    for p, row in zip(paths, rows):
        with p.open('rb') as stream:
            if digest(stream) != row['sha256']: raise ValueError('Source changed: ' + str(p))
    os.replace(temporary, ARCHIVE)
    removed = []
    try:
        for p, row in zip(paths, rows):
            if p.suffix == '.wav':
                checked(p).unlink()
                removed.append(row)
    finally:
        total = sum(r['bytes'] for r in removed)
        receipt('ir-lossless-archive', dict(archive=str(ARCHIVE.relative_to(ROOT)),
                archive_bytes=ARCHIVE.stat().st_size, deleted_bytes=total,
                net_saved_bytes=total - ARCHIVE.stat().st_size, deleted=removed,
                restore='python tools/manage_authoring_storage.py restore --apply'))


def restore(apply):
    checked(CAPTURE)
    with zipfile.ZipFile(checked(ARCHIVE)) as z:
        rows = verify(z)
        for row in rows:
            p = checked(CAPTURE / row['file'])
            if p.exists():
                with p.open('rb') as stream:
                    if digest(stream) != row['sha256']: raise ValueError('Existing file differs: ' + str(p))
        print('Verified archive:', len(rows), 'files', flush=True)
        if not apply: return
        CAPTURE.mkdir(exist_ok=True)
        for row in rows:
            p = CAPTURE / row['file']
            if p.exists(): continue
            partial = p.with_suffix(p.suffix + '.restore-partial')
            with partial.open('xb') as out, z.open(row['file']) as src:
                while data := src.read(CHUNK): out.write(data)
            with partial.open('rb') as stream:
                if digest(stream) != row['sha256']: raise ValueError('Restore failed')
            os.replace(partial, p)
        print('Restored captures; archive retained', flush=True)


def clean_cache(apply):
    cache = checked(ROOT / 'build/distill_cache')
    paths = [checked(p) for p in sorted(cache.rglob('*.f32'))]
    print('Regenerable NAM cache:', len(paths), 'files;', sum(p.stat().st_size for p in paths), 'bytes', flush=True)
    if not apply: return
    rows = []
    for p in paths:
        with p.open('rb') as stream: sha = digest(stream)
        rows.append(dict(file=p.relative_to(ROOT).as_posix(), bytes=p.stat().st_size, sha256=sha))
    # Preserve models.txt and all trained models; only generated raw audio is selected.
    receipt('nam-cache-cleanup-plan', dict(files=rows))
    removed = []
    try:
        for p, row in zip(paths, rows):
            checked(p).unlink(); removed.append(row)
    finally:
        receipt('nam-cache-cleanup', dict(deleted=removed, deleted_bytes=sum(r['bytes'] for r in removed)))


def clean_legacy(apply):
    pack = ROOT / 'Pedal Pack/BigSky'
    bank = json.loads((pack / 'ir/bank.json').read_text())
    active = {(pack / s['file']).resolve() for s in bank['states']}
    paths = []
    for parent in [ROOT / 'build/bigsky-ir-capture', pack / 'ir']:
        for typ in range(12):
            folder = checked(parent / f'{typ:02d}')
            for d in ['000', '050', '100']:
                for m in ['000', '100']:
                    p = checked(folder / f'd{d}_m{m}.wav')
                    if p.resolve() in active: raise ValueError('Legacy path is active')
                    if p.is_file(): paths.append(p)
    print('Unreferenced obsolete IR:', len(paths), 'files;', sum(p.stat().st_size for p in paths), 'bytes')
    if not apply: return
    rows = []
    for p in paths:
        with p.open('rb') as stream: sha = digest(stream)
        rows.append(dict(file=p.relative_to(ROOT).as_posix(), bytes=p.stat().st_size, sha256=sha))
    receipt('legacy-ir-cleanup-plan', dict(files=rows))
    removed = []
    try:
        for p, row in zip(paths, rows):
            checked(p).unlink(); removed.append(row)
    finally:
        receipt('legacy-ir-cleanup', dict(deleted=removed, deleted_bytes=sum(r['bytes'] for r in removed)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['archive', 'restore', 'clean-cache', 'clean-legacy-ir'])
    parser.add_argument('--apply', action='store_true', help='Perform changes; otherwise preview only')
    a = parser.parse_args()
    {'archive': archive, 'restore': restore, 'clean-cache': clean_cache,
     'clean-legacy-ir': clean_legacy}[a.command](a.apply)
