"""Pack or restore the locked tools as small GitHub text files. Uses no network."""
import argparse
import base64
import hashlib
import json
import lzma
from pathlib import Path, PurePosixPath
from textwrap import fill

LOCK_FILE = 'config/release-lock.json'
PART_SIZE = 12000


def digest(data):
    return hashlib.sha256(data).hexdigest()


def safe_path(name):
    path = PurePosixPath(name)
    if (not path.parts or path.is_absolute() or '..' in path.parts
            or path.as_posix() != name or ':' in name or '\\' in name):
        raise ValueError(f'Invalid snapshot path: {name!r}')
    return Path(*path.parts)


def verify_files(files, expected_lock_sha256):
    lock = files[LOCK_FILE]
    if digest(lock) != expected_lock_sha256:
        raise ValueError('Snapshot lock SHA-256 differs from the selected GitHub commit')
    locked_files = json.loads(lock)['files']
    if files.keys() != {LOCK_FILE, *locked_files}:
        raise ValueError('Snapshot paths differ from the release lock')
    for name, metadata in locked_files.items():
        if digest(files[name]) != metadata['sha256']:
            raise ValueError(f'Snapshot file SHA-256 mismatch: {name}')


def make_snapshot(root):
    lock = (root / LOCK_FILE).read_bytes()
    files = {LOCK_FILE: lock}
    for name in json.loads(lock)['files']:
        files[name] = (root / safe_path(name)).read_bytes()
    lock_sha = digest(lock)
    verify_files(files, lock_sha)
    encoded = base64.b64encode(lzma.compress(b''.join(files.values()))).decode('ascii')
    parts = {f'part-{i // PART_SIZE + 1:02}.txt': encoded[i:i + PART_SIZE]
             for i in range(0, len(encoded), PART_SIZE)}
    manifest = {
        'format': 1,
        'lockSha256': lock_sha,
        'files': [{'path': name, 'size': len(data)} for name, data in files.items()],
        'parts': [{'name': name, 'sha256': digest(text.encode('ascii'))}
                  for name, text in parts.items()],
    }
    return {**{name: fill(text, width=100) + '\n' for name, text in parts.items()},
            'manifest.json': json.dumps(manifest, ensure_ascii=False, indent=2) + '\n'}


def restore(snapshot, output, expected_lock_sha256):
    expected_lock_sha256 = expected_lock_sha256.strip().lower()
    manifest = json.loads((snapshot / 'manifest.json').read_bytes())
    if manifest['format'] != 1 or manifest['lockSha256'] != expected_lock_sha256:
        raise ValueError('Snapshot manifest does not match the selected GitHub lock and format')
    parts = []
    for index, entry in enumerate(manifest['parts'], 1):
        name = f'part-{index:02}.txt'
        if entry['name'] != name:
            raise ValueError(f'Invalid snapshot part order: expected {name}')
        encoded = b''.join((snapshot / name).read_bytes().split())
        if digest(encoded) != entry['sha256']:
            raise ValueError(f'Snapshot part SHA-256 mismatch: {name}')
        parts.append(encoded)
    payload = lzma.decompress(base64.b64decode(b''.join(parts), validate=True))

    files = {}
    offset = 0
    for entry in manifest['files']:
        name, size = entry['path'], entry['size']
        safe_path(name)
        if name in files or type(size) is not int or size < 0 or offset + size > len(payload):
            raise ValueError(f'Invalid snapshot file descriptor: {name}')
        files[name] = payload[offset:offset + size]
        offset += size
    if offset != len(payload):
        raise ValueError('Snapshot payload length does not match the manifest')
    verify_files(files, expected_lock_sha256)

    output.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        path = output / safe_path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return {'restoredFiles': len(files), 'lockSha256': expected_lock_sha256}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest='command', required=True)
    for command in ('pack', 'check'):
        command_parser = subparsers.add_parser(command)
        command_parser.add_argument('root', type=Path)
        command_parser.add_argument('snapshot', type=Path)
    restore_parser = subparsers.add_parser('restore')
    restore_parser.add_argument('snapshot', type=Path)
    restore_parser.add_argument('output', type=Path)
    restore_parser.add_argument('--lock-sha256', required=True)
    args = parser.parse_args()
    try:
        if args.command == 'restore':
            print(json.dumps(restore(args.snapshot, args.output, args.lock_sha256)))
        else:
            snapshot = make_snapshot(args.root)
            if args.command == 'check':
                for name, content in snapshot.items():
                    if (args.snapshot / name).read_bytes() != content.encode('utf-8'):
                        raise ValueError(f'Generated snapshot is out of date: {name}')
            else:
                args.snapshot.mkdir(parents=True, exist_ok=True)
                for name, content in snapshot.items():
                    (args.snapshot / name).write_bytes(content.encode('utf-8'))
            print(json.dumps({'snapshotFiles': len(snapshot), 'status': 'ready'}))
    except (OSError, ValueError, TypeError, KeyError, lzma.LZMAError) as exc:
        parser.exit(1, f'GitHub snapshot blocked: {exc}\n')


if __name__ == '__main__':
    main()
