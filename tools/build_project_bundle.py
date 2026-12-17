"""Maintenance commands for the offline Project distribution."""
import argparse
import json
import re
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from preflight import PROJECT_PROMPT, RAG, check, project_rag, write_json
from release_contract import LOCK, ROOT, load_lock, sha256


def refresh_lock(release):
    if not re.fullmatch(r'4\.3\.1-local\.[1-9][0-9]*', release):
        raise ValueError('Use an ID like 4.3.1-local.1')
    for name in (PROJECT_PROMPT, RAG):
        if release not in (ROOT / name).read_text(encoding='utf-8').splitlines()[0]:
            raise ValueError(f'Update the release ID on the first line of {name}')
    lock, _ = load_lock()
    lock['toolkitRelease'] = release
    for name in lock['files']:
        lock['files'][name]['sha256'] = sha256((ROOT / name).read_bytes())
    # A framework change requires a separate, explicit change to its version and pin.
    framework = lock['framework']
    if framework['sha256'] != lock['files'][framework['path']]['sha256']:
        raise ValueError('Framework changed. Review and update its explicit pin first.')
    write_json(LOCK, lock)


def build_bundle(destination):
    result = check()
    if result['status'] != 'ready':
        raise ValueError('; '.join(result['errors']))
    lock, lock_hash = load_lock()
    release = lock['toolkitRelease']
    if destination.exists():
        raise ValueError('Choose a new destination to preserve existing Project sets')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as scratch:
        staging = Path(scratch) / 'project'
        staging.mkdir()
        (staging / f'Project_Prompt_{release}.txt').write_bytes((ROOT / PROJECT_PROMPT).read_bytes())
        (staging / f'Project_RAG_{release}.md').write_bytes(project_rag(ROOT))
        zip_path = staging / f'Voc_Toolkit_{release}.zip'
        names = sorted({*lock['files'], LOCK.relative_to(ROOT).as_posix()})
        with ZipFile(zip_path, 'w', compression=ZIP_DEFLATED) as archive:
            for name in names:
                archive.writestr(ZipInfo(name), (ROOT / name).read_bytes(), compress_type=ZIP_DEFLATED)
        zip_hash = sha256(zip_path.read_bytes())
        staging.rename(destination)
    return {'toolkitRelease': release, 'lockSha256': lock_hash, 'zipSha256': zip_hash, 'files': len(names)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('refresh-lock').add_argument('release')
    commands.add_parser('build').add_argument('destination', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'refresh-lock':
            refresh_lock(args.release)
        else:
            print(json.dumps(build_bundle(args.destination)))
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f'Project bundle blocked: {error}\n')


if __name__ == '__main__':
    main()
