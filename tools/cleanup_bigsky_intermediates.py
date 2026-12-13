"""Remove reviewed obsolete BigSky audio only; default is a dry run."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# These are superseded engine renders. Retain every report and source capture.
RENDERS = """bigsky-blended-sweep-final
bigsky-hybrid-render-1
bigsky-hybrid-render-final
bigsky-hybrid-render-mls
bigsky-hybrid-render-scheduled
bigsky-hybrid-render-separated
bigsky-hybrid-render-swell-reset
bigsky-hybrid-render-windowed
bigsky-mod-continuous-final
bigsky-mod-engine-unseen
bigsky-mod-static-reference
bigsky-mod-unseen-static
bigsky-mod-zero-regression
bigsky-smooth-default-final
bigsky-smooth-default-render
bigsky-smooth-sweep-final
bigsky-span-sweep-final
bigsky-sweep-host-fp-final
bigsky-swell-envelope-comparison
bigsky-swell-trigger-envelope-comparison
bigsky-review-performance/pair0-0
bigsky-review-performance/pair0-1
bigsky-review-performance/pair1-0
bigsky-review-performance/pair1-1""".splitlines()


def candidates():
    specs = [(ROOT / 'build' / name, '.f32') for name in RENDERS]
    # Invalid early 72-state mono-folded experiment, explicitly superseded.
    specs.append((ROOT / 'build/bigsky-ir-capture', '.wav'))
    for folder, suffix in specs:
        if folder.is_symlink() or folder.resolve() != folder:
            raise ValueError('Unexpected directory redirection: ' + str(folder))
        for path in sorted(folder.glob('*' + suffix)):
            if path.is_symlink() or path.resolve().parent != folder:
                raise ValueError('Unexpected file redirection: ' + str(path))
            if path.is_file():
                yield path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    paths = list(candidates())
    size = sum(p.stat().st_size for p in paths)
    print(json.dumps(dict(apply=args.apply, files=len(paths), bytes=size,
                          GiB=round(size / 2**30, 4))))
    if not args.apply or not paths:
        return
    receipt_dir = ROOT / 'docs/maintenance'
    receipt_dir.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    receipt = receipt_dir / ('ir-cleanup-' + stamp + '.json')
    rows = []
    for path in paths:
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        rows.append(dict(file=path.relative_to(ROOT).as_posix(),
                         bytes=path.stat().st_size, sha256=digest, deleted=False))
    report = dict(created_utc=stamp, purpose='Superseded BigSky generated audio; reports retained',
                  planned_bytes=size, files=rows)
    def save():
        receipt.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    save()
    try:
        for path, row in zip(paths, rows):
            path.unlink()
            row['deleted'] = True
    finally:
        report['deleted_bytes'] = sum(r['bytes'] for r in rows if r['deleted'])
        report['deleted_files'] = sum(r['deleted'] for r in rows)
        save()
    print('Receipt:', receipt)


if __name__ == '__main__':
    main()
