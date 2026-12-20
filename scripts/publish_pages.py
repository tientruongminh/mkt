"""Publish one finished local run to the GitLab Pages repository.

    python scripts/publish_pages.py                 # newest run -> build site/ -> commit + push
    python scripts/publish_pages.py --run <id>      # a chosen run
    python scripts/publish_pages.py --no-push       # build and commit locally only

Steps: make_site.py builds var/site/ (only sources marked `access: free` in sources.yaml). The Pages repo
(var/pages, a clone of the GitLab repo) gets that folder as site/ plus the CI file and README from
deploy/pages/, then git commit + push. GitLab only ever receives the front end and its JSON.
Nothing is pushed when the data has not changed. GitLab's `pages` job then publishes the page.

app/server.py calls this after every successful run (set MI_PUBLISH_PAGES=0 to turn it off), so a
future scheduler only has to run `python app/server.py --once`.
Log lines use the pipeline format ("  pages       DONE     ...") so the live page can show them.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]      # project root (scripts/..)
SITE = ROOT / 'var' / 'site'
DEFAULT_REPO = ROOT / 'var' / 'pages'
TEMPLATE = ROOT / 'deploy' / 'pages'      # .gitlab-ci.yml and README.md of the Pages repo
MARKER = '.mi-static-site'
SSH_NOISE = re.compile(r'post-quantum|store now, decrypt later|server may need to be upgraded', re.I)


def log(tag, text=''):
    print(f'  {"pages":<11} {tag:<8} {text}'.rstrip(), flush=True)


def git(repo, *args, check=True):
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
    result = subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True,
                            encoding='utf-8', errors='replace', env=env)
    output = '\n'.join(line for line in (result.stdout + result.stderr).splitlines() if not SSH_NOISE.search(line))
    if check and result.returncode:
        raise RuntimeError(f'git {args[0]} failed: {output.strip()[-400:]}')
    return result.returncode, output


def publish(run=None, repo=DEFAULT_REPO, push=True):
    if not (repo / '.git').is_dir():
        raise RuntimeError(f'{repo} is not a git repository: clone the GitLab Pages repo into var/pages first')
    log('START', f'repo={repo.name}' + (f' run={run}' if run else ''))

    command = [sys.executable, str(ROOT / 'scripts' / 'make_site.py')] + (['--run', run] if run else [])
    built = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace',
                           env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    if built.returncode:
        raise RuntimeError('make_site.py failed: ' + (built.stdout + built.stderr).strip()[-400:])
    edition = re.search(r'\(#(\d+)\)', built.stdout)
    number = edition.group(1) if edition else None
    log('INFO', 'site built' + (f' edition=#{number}' if number else ''))

    target = repo / 'site'
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(SITE, target, ignore=shutil.ignore_patterns(MARKER))
    for name in ('.gitlab-ci.yml', 'README.md'):
        shutil.copy2(TEMPLATE / name, repo / name)

    git(repo, 'add', '-A', 'site', '.gitlab-ci.yml', 'README.md')
    if git(repo, 'diff', '--cached', '--quiet', check=False)[0] == 0:
        # A push that failed earlier (no network) leaves commits behind: send them now.
        ahead = git(repo, 'rev-list', '--count', '@{u}..HEAD', check=False)
        if push and ahead[0] == 0 and ahead[1].strip() not in ('', '0'):
            git(repo, 'push', '-q', 'origin', 'HEAD')
            log('DONE', f'unchanged=1 pushed_pending={ahead[1].strip()}')
            return 'pushed'
        log('DONE', 'unchanged=1 (same data as the page already online)')
        return 'unchanged'
    message = 'Cập nhật bản tin' + (f' #{number}' if number else '') + (f' (run {run[:8]})' if run else '')
    git(repo, 'commit', '-q', '-m', message)
    commit = git(repo, 'rev-parse', '--short', 'HEAD')[1].strip()
    if not push:
        log('DONE', f'commit={commit} pushed=0')
        return commit
    git(repo, 'push', '-q', 'origin', 'HEAD')
    log('DONE', f'commit={commit} pushed=1')
    return commit


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--run', help='run id (32 hex); default: newest successful run')
    parser.add_argument('--repo', type=Path, default=DEFAULT_REPO, help=f'Pages repository (default: {DEFAULT_REPO})')
    parser.add_argument('--no-push', action='store_true', help='commit locally without pushing')
    args = parser.parse_args()
    try:
        publish(args.run, args.repo.resolve(), push=not args.no_push)
    except Exception as error:
        log('STOPPED', str(error))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
