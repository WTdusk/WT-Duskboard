"""Measure or apply transparent NTFS compression to a local IR matrix bank."""

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def matrices(pack):
    bank_path = pack/'ir/bank.json'
    bank = json.loads(bank_path.read_text(encoding='utf-8'))
    matrix_root = (pack/'ir/matrices').resolve(strict=True)
    if matrix_root != pack/'ir/matrices':
        raise ValueError('Expected the matrix directory inside the supplied pack')
    paths = {}
    for state in bank['states']:
        path = (pack/state['file']).resolve(strict=True)
        if path.parent != matrix_root or path.suffix.lower() != '.wav' or path in paths:
            raise ValueError(f'Invalid or repeated matrix path: {path}')
        paths[path] = state['sha256']
    if not paths:
        raise ValueError('Empty IR matrix bank')
    return bank_path, paths


def get_storage_reader():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    size = kernel.GetCompressedFileSizeW
    size.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint32)]
    size.restype = ctypes.c_uint32

    def read_storage(path):
        high = ctypes.c_uint32()
        ctypes.set_last_error(0)
        low = size(str(path), ctypes.byref(high))
        if low == 0xffffffff and ctypes.get_last_error():
            raise ctypes.WinError(ctypes.get_last_error())
        return (high.value << 32) | low

    return read_storage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pack', type=Path)
    parser.add_argument('--report', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--apply', action='store_true', help='Enable compression on the manifest-listed WAVs')
    mode.add_argument('--undo', action='store_true', help='Remove NTFS compression from the manifest-listed WAVs')
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('NTFS measurement and compression require Windows')
    if args.report and args.report.exists():
        parser.error('Choose a new report file')
    pack = args.pack.resolve(strict=True)
    bank, paths = matrices(pack)
    bank_hash = sha256(bank)
    read_storage = get_storage_reader()
    before = {path: read_storage(path) for path in paths}
    for path, expected in paths.items():
        if sha256(path) != expected:
            raise ValueError(f'Matrix SHA-256 mismatch before operation: {path}')
    if args.apply or args.undo:
        # Explicit names limit the operation to the validated WAVs.
        compact = Path(os.environ['SystemRoot'])/'System32/compact.exe'
        wavs = list(paths)
        for i in range(0, len(wavs), 32):
            subprocess.run([compact, '/C' if args.apply else '/U', '/Q',
                            *[p.name for p in wavs[i:i+32]]],
                           cwd=wavs[0].parent, check=True)
        for path, expected in paths.items():
            if sha256(path) != expected:
                raise ValueError(f'Matrix SHA-256 mismatch after operation: {path}')
        if sha256(bank) != bank_hash:
            raise ValueError('IR bank changed during the operation')
    files = [dict(file=path.name, sha256=expected, logical_bytes=path.stat().st_size,
                  stored_before=before[path], stored_after=read_storage(path))
             for path, expected in paths.items()]
    report = dict(pack=str(pack), bank_sha256=bank_hash,
                  action='compress' if args.apply else 'decompress' if args.undo else 'measure',
                  verified_sha256=True, matrices=len(files),
                  **{key: sum(row[key] for row in files)
                     for key in ('logical_bytes', 'stored_before', 'stored_after')},
                  files=files)
    if args.report:
        with args.report.open('x', encoding='utf-8') as output:
            json.dump(report, output, indent=2)
            output.write('\n')
    print(json.dumps({key: value for key, value in report.items() if key != 'files'}, ensure_ascii=True))


if __name__ == '__main__':
    main()
