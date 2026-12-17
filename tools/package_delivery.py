"""Bundle the unchanged artifacts of a completed quiz release for web delivery."""
import argparse
import io
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from preflight import write_bytes_atomic
from release_contract import sha256


def package_release(release_dir, destination):
    if destination.suffix.lower() != '.zip':
        raise ValueError('Use a .zip destination outside the release directory')
    if destination.resolve().is_relative_to(release_dir.resolve()):
        raise ValueError('Keep the release directory unchanged')
    report_raw = (release_dir / 'release.json').read_bytes()
    report = json.loads(report_raw)
    if report['state'] != 'released':
        raise ValueError('Only a completed release can be packaged')
    artifacts = {name: (release_dir / name).read_bytes() for name in ('quiz.html', 'review.md')}
    for name, raw in artifacts.items():
        if sha256(raw) != report['artifacts'][name]:
            raise ValueError(f'Published artifact hash mismatch: {name}')
    artifacts['release.json'] = report_raw
    buffer = io.BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_DEFLATED) as archive:
        for name, raw in artifacts.items():
            archive.writestr(name, raw)
    with ZipFile(buffer) as archive:
        if archive.testzip() or any(archive.read(name) != raw for name, raw in artifacts.items()):
            raise ValueError('Delivery ZIP failed integrity verification')
    payload = buffer.getvalue()
    write_bytes_atomic(destination, payload, overwrite=False)
    return {'label': report['label'], 'htmlSha256': sha256(artifacts['quiz.html']), 'zipSha256': sha256(payload)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release_dir', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(package_release(args.release_dir, args.destination)))
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f'Delivery ZIP blocked: {error}\n')
