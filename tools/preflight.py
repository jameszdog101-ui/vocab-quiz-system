"""Check locked tools/framework before generation; optionally initialize a timed run."""
import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from release_contract import ROOT, load_lock, sha256

PROJECT_PROMPT = 'ChatGPT_Project_Prompt_v4.3.1.txt'
RAG = '單字自動命題_RAG_v4.3.1_啟動檢查與正式交付.md'
CEFR = 'CEFR_英文單字四選一命題清單.md'


def project_rag(root):
    return (root / RAG).read_bytes().rstrip() + b'\n\n---\n\n' + (root / CEFR).read_bytes()


def write_bytes_atomic(path, content, *, overwrite=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.tmp-', delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(content)
        if overwrite:
            tmp.replace(path)
        elif os.name == 'nt':
            tmp.rename(path)
        else:
            os.link(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def write_json(path, value, *, overwrite=True):
    content = json.dumps(value, ensure_ascii=False, indent=2).encode('utf-8')
    write_bytes_atomic(path, content, overwrite=overwrite)


def check(root=ROOT, *, project_prompt=None, project_rag_path=None):
    errors = []
    report = {'version': '4.3.1', 'createdAt': datetime.now(timezone.utc).isoformat(),
              'status': 'blocked', 'errors': errors, 'pythonVersion': platform.python_version(), 'files': {}}
    try:
        lock, lock_sha = load_lock(root)
        report['lockSha256'] = lock_sha
        report['toolkitRelease'] = lock.get('toolkitRelease')
        if (project_prompt is None) != (project_rag_path is None):
            errors.append('Provide both Project Prompt and Project RAG, or neither')
        if sys.version_info < (3, 10): errors.append('Python 3.10+ is required')
        for name, expected in lock['files'].items():
            path = (root/name).resolve()
            if not path.is_relative_to(root.resolve()): raise ValueError('Lock path escapes repository')
            if not path.is_file(): errors.append(f'Missing required file: {name}'); continue
            raw = path.read_bytes(); digest = sha256(raw)
            report['files'][name] = digest
            if digest != expected['sha256']: errors.append(f'Version/hash mismatch: {name}')
            if path.suffix == '.py':
                try: compile(raw.decode('utf-8-sig'), str(path), 'exec')
                except (SyntaxError, UnicodeError) as exc: errors.append(f'Cannot compile {name}: {exc}')
        framework = lock['framework']
        if report['files'].get(framework['path']) != framework['sha256']:
            errors.append('Specified Framework is unavailable or has changed')
        if not errors and project_prompt is not None:
            if project_prompt.read_bytes() != (root / PROJECT_PROMPT).read_bytes():
                errors.append('Project Prompt does not match this toolkit release')
            if project_rag_path.read_bytes() != project_rag(root):
                errors.append('Project RAG does not match this toolkit release')
        try:
            node = subprocess.run(['node', '--version'], capture_output=True, text=True, timeout=10, check=True)
            report['nodeVersion'] = node.stdout.strip()
        except (OSError, subprocess.SubprocessError) as exc: errors.append(f'Node unavailable: {exc}')
        # Probe imports/CLI without running generation or third-party code.
        if not errors:
            scripts = ['validate_bank.py', 'finalize_bank.py', 'apply_question_patch.py', 'release_quiz.py',
                       'run_progress.py']
            if 'tools/grammar_design.py' in lock['files']:
                scripts.append('grammar_design.py')
            for script in scripts:
                try:
                    subprocess.run([sys.executable, str(root/'tools'/script), '--help'],
                                   capture_output=True, text=True, timeout=15, check=True)
                except (OSError, subprocess.SubprocessError) as exc: errors.append(f'Tool cannot execute: {script}: {exc}')
    except (OSError, ValueError, KeyError, TypeError) as exc: errors.append(f'Cannot load required version: {exc}')
    report['status'] = 'ready' if not errors else 'blocked'
    return report


def initialize(run_dir, run_id, repair_reason='', **project_files):
    if run_dir.exists(): raise ValueError('Run directory already exists; resume it instead of overwriting its history')
    report = check(**project_files)
    write_json(run_dir/'preflight.json', report)
    if report['status'] == 'ready':
        write_json(run_dir/'progress.json', {'schemaVersion': 2, 'runId': run_id, 'createdAt': report['createdAt'],
            'preflightLockSha256': report['lockSha256'], 'historyMode': 'repair' if repair_reason else 'new',
            'toolkitRelease': report.get('toolkitRelease'),
            'repairReason': repair_reason, 'events': [], 'activeStage': None, 'completedQuestionIds': [],
            'bankSha256': None, 'totalsSeconds': {s: None for s in ['source','generate','review','revise','export','verify']}})
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run-dir', type=Path); ap.add_argument('--run-id')
    ap.add_argument('--repair-reason', default=''); ap.add_argument('--output', type=Path)
    ap.add_argument('--project-prompt', type=Path)
    ap.add_argument('--project-rag', type=Path)
    args = ap.parse_args()
    if args.run_dir and not args.run_id: ap.error('--run-id is required with --run-dir')
    try:
        project_files = dict(project_prompt=args.project_prompt, project_rag_path=args.project_rag)
        result = (initialize(args.run_dir, args.run_id, args.repair_reason, **project_files)
                  if args.run_dir else check(**project_files))
        if args.output: write_json(args.output, result)
        print(json.dumps({k: result.get(k) for k in ('status', 'errors', 'toolkitRelease', 'lockSha256')}, ensure_ascii=False))
        return 0 if result['status'] == 'ready' else 1
    except (OSError, ValueError) as exc:
        ap.exit(1, f'Preflight blocked: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
