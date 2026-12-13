"""Close out BigSky authoring media with a verified, path-preserving local archive."""

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import sys
import zipfile

from manage_authoring_storage import ROOT, checked, digest, receipt


ARCHIVE = ROOT / 'archives/bigsky-authoring-closeout.zip'
INDEX = '_archive_manifest.json'
WAVES = (
    'bigsky-acceptance-listening/source', 'bigsky-extended-tails',
    'bigsky-independent-reference', 'bigsky-ir-verification',
    'bigsky-mod-calibration', 'bigsky-mod-unseen-check', 'bigsky-predelay-capture',
    'bigsky-swell-attack-calibration', 'bigsky-swell-identified',
    'bigsky-swell-mls', 'bigsky-swell-mls-grid', 'bigsky-swell-mls-derived',
    'bigsky-swell-mls-predelay', 'bigsky-swell-mls-predelay-derived',
    'bigsky-swell-mls-windowed', 'bigsky-swell-mls-windowed-preserved-v2',
    'bigsky-swell-mono-calibration', 'bigsky-swell-mono-short',
    'bigsky-swell-periodic', 'bigsky-swell-side-grid', 'bigsky-swell-sine',
    'bigsky-swell-trigger-calibration',
    'chorale-20261118/capture-default-mod', 'chorale-20261118/bank-C_calibrated',
    'chorale-20261118/bank-E_recaptured_calibrated', 'chorale-20261118/calibration',
    'chorale-20261118/holdout', 'chorale-20261118/listen-original',
    'chorale-20261118/listen-new', 'bigsky-adaptive-20261119/magneto-low',
)
STEREO_INPUTS = (
    'bigsky-independent-reference',
    'bigsky-mod-calibration', 'bigsky-mod-unseen-check',
    'bigsky-swell-attack-calibration', 'bigsky-swell-mono-calibration',
    'bigsky-swell-mono-short', 'bigsky-swell-side-grid', 'bigsky-swell-trigger-calibration',
    'chorale-20261118/calibration', 'chorale-20261118/holdout',
)
# Compact benchmark tools use the acceptance input directly. Keep that input
# and its WAV accessible; historical engine results are recoverable on demand.
EXPLICIT = ('Pedal Pack/BigSky/BigSky.vst3',)
OFFICIAL_LISTENING = 'release/Pedal-Lab-0.70/previews/bigsky-listening'
LISTENING_COPIES = ('build/bigsky-acceptance-listening/listen', 'build/previews-tests/bigsky-listening')


def relative(name):
    p = PurePosixPath(name)
    if not p.parts or p.as_posix() != name or p.is_absolute() or '..' in p.parts or ':' in name or '\\' in name:
        raise ValueError(f'Unsafe archive path: {name}')
    return ROOT.joinpath(*p.parts)


def local(path):
    checked(path)
    if path.exists() and (path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                          if sys.platform == 'win32' else path.is_symlink()):
        raise ValueError(f'Redirected path: {path}')
    return path


def file_sha(path):
    with local(path).open('rb') as stream:
        return digest(stream)


def files_under(folder, pattern, recurse=False):
    folder = local(relative(folder))
    for p in sorted(folder.rglob(pattern) if recurse else folder.glob(pattern)):
        if local(p).is_file():
            yield p


def archive_paths():
    paths = {relative(name) for name in EXPLICIT}
    for name in WAVES:
        paths.update(files_under('build/'+name, '*.wav', recurse=True))
    for name in STEREO_INPUTS:
        paths.add(relative(f'build/{name}/input.f32'))
    paths.update(files_under('build/bigsky-acceptance-listening/engine', '*.f32'))
    paths.add(relative('build/bigsky-swell-trigger-calibration/measured-side-envelope.f32'))
    return sorted(p for p in paths if local(p).is_file())


def verify(z):
    doc = json.loads(z.read(INDEX))
    rows = doc['files']
    if doc['version'] != 1 or len({row['file'] for row in rows}) != len(rows):
        raise ValueError('Invalid authoring archive manifest')
    blobs = {}
    for row in rows:
        relative(row['file'])
        sha = row['sha256']
        if len(sha) != 64 or any(c not in '0123456789abcdef' for c in sha):
            raise ValueError('Invalid blob hash')
        if blobs.setdefault(sha, row['bytes']) != row['bytes']:
            raise ValueError('Conflicting blob sizes')
    names = {INDEX} | {'blob/'+sha for sha in blobs}
    if set(z.namelist()) != names or len(z.namelist()) != len(names):
        raise ValueError('Archive entries differ from manifest')
    for sha, size in blobs.items():
        item = z.getinfo('blob/'+sha)
        with z.open(item) as stream:
            if item.file_size != size or digest(stream) != sha:
                raise ValueError(f'Archive SHA-256 mismatch: {item.filename}')
    return rows


def stored(path):
    if sys.platform == 'win32':
        from compact_ir_matrices import get_storage_reader
        return get_storage_reader()(path)
    return path.stat().st_size


def make_archive(paths):
    temporary = local(ARCHIVE.with_suffix('.partial.zip'))
    if temporary.exists():
        raise ValueError(f'Inspect the previous partial archive: {temporary}')
    rows, written = [], set()
    with zipfile.ZipFile(temporary, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=3) as z:
        for i, path in enumerate(paths, 1):
            sha = file_sha(path)
            rows.append(dict(file=path.relative_to(ROOT).as_posix(), bytes=path.stat().st_size, sha256=sha))
            if sha not in written:
                z.write(path, 'blob/'+sha)
                written.add(sha)
            if i % 25 == 0:
                print(f'Archived {i}/{len(paths)} paths', flush=True)
        z.writestr(INDEX, json.dumps(dict(version=1, files=rows), ensure_ascii=False, indent=2))
    with zipfile.ZipFile(temporary) as z:
        verify(z)
    os.replace(temporary, ARCHIVE)
    return rows


def archive(apply):
    paths = archive_paths()
    print(f'{len(paths)} expanded authoring paths, {sum(x.stat().st_size for x in paths):,} logical bytes', flush=True)
    if not apply or not paths:
        return
    if ARCHIVE.exists():
        with zipfile.ZipFile(local(ARCHIVE)) as z:
            rows = verify(z)
    else:
        local(ARCHIVE.parent)
        rows = make_archive(paths)
    by_name = {row['file']: row for row in rows}
    plan = []
    for path in paths:
        row = by_name.get(path.relative_to(ROOT).as_posix())
        if not row or file_sha(path) != row['sha256']:
            raise ValueError(f'Expanded authoring file differs from verified archive: {path}')
        plan.append((path, dict(row, stored_bytes=stored(path))))
    removed = []
    try:
        for path, row in plan:
            local(path).unlink()
            removed.append(row)
    finally:
        receipt('bigsky-authoring-closeout', dict(archive=ARCHIVE.relative_to(ROOT).as_posix(),
                archive_bytes=ARCHIVE.stat().st_size, archived_paths=len(rows),
                removed=removed, removed_stored_bytes=sum(row['stored_bytes'] for row in removed)))


def restore(apply, prefixes):
    with zipfile.ZipFile(local(ARCHIVE)) as z:
        rows = verify(z)
        selected = [row for row in rows if not prefixes or any(
            row['file'] == prefix or row['file'].startswith(prefix+'/') for prefix in prefixes)]
        print(f'{len(rows)} archive paths verified; {len(selected)} selected', flush=True)
        if not selected:
            raise ValueError('No paths matched the supplied prefix')
        if not apply:
            return
        for row in selected:
            path = local(relative(row['file']))
            if path.exists() and file_sha(path) != row['sha256']:
                raise ValueError(f'Refusing to overwrite a different local file: {path}')
        for row in selected:
            path = local(relative(row['file']))
            if path.exists():
                continue
            local(path.parent).mkdir(parents=True, exist_ok=True)
            partial = local(path.with_name(path.name+'.restore-partial'))
            with partial.open('xb') as out, z.open('blob/'+row['sha256']) as source:
                shutil.copyfileobj(source, out)
            if file_sha(partial) != row['sha256']:
                raise ValueError(f'Restored file failed SHA-256: {path}')
            os.replace(partial, path)


def clean_copies(apply):
    protected = local(relative(OFFICIAL_LISTENING))
    plan = []
    for folder in LISTENING_COPIES:
        for path in files_under(folder, '*.wav'):
            reference = local(protected/path.name)
            sha = file_sha(path)
            if not reference.is_file() or sha != file_sha(reference):
                raise ValueError(f'Published listening copy is different: {path}')
            plan.append((path, dict(file=path.relative_to(ROOT).as_posix(),
                                   retained=reference.relative_to(ROOT).as_posix(),
                                   sha256=sha, stored_bytes=stored(path))))
    print(f'{len(plan)} verified published listening duplicates', flush=True)
    if not apply or not plan:
        return
    removed = []
    try:
        for path, row in plan:
            local(path).unlink()
            removed.append(row)
    finally:
        receipt('bigsky-listening-duplicates', dict(removed=removed,
                removed_stored_bytes=sum(row['stored_bytes'] for row in removed)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('archive', 'restore', 'clean-copies'))
    parser.add_argument('--prefix', action='append', default=[])
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if args.prefix and args.command != 'restore':
        parser.error('--prefix applies only to restore')
    if args.command == 'restore':
        restore(args.apply, [p.replace('\\', '/').rstrip('/') for p in args.prefix])
    elif args.command == 'archive':
        archive(args.apply)
    else:
        clean_copies(args.apply)


if __name__ == '__main__':
    main()
