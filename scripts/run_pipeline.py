"""Run collection through extraction, verification and file exports on Python 3.9."""

import os
from pathlib import Path
import sys
import subprocess


def export_review(state):
    from mi.pipeline import build_context
    from mi.core.storage import encode
    from mi.core.status import SourceType, ValueType

    ctx = build_context(False, state_dir=state)
    try:
        docs = {doc.id: doc for doc in ctx.store.all_documents()
                if not doc.is_internal and doc.how_found != 'internal'
                and doc.value_type != ValueType.INTERNAL and doc.source_type != SourceType.INTERNAL}
        result = {'documents': list(docs.values())}
        for collection in ('figure_decisions', 'research_insights', 'mapping_proposal_errors', 'metric_suggestions'):
            result[collection] = [row for row in ctx.store.records(collection)
                                  if row.get('document_id') in docs and row.get('file_version_id')
                                  == docs[row['document_id']].file_version_id]
        result['web_search_queries'] = ctx.store.records('web_search_queries')
        history_output = {'sources': ctx.store.records('source_history'),
                          'checks': ctx.store.records('source_checks')}
        history_file = state / 'source_history.json'
        history_tmp = history_file.with_suffix('.tmp')
        history_tmp.write_text(encode(history_output), encoding='utf-8')
        history_tmp.replace(history_file)
        target = state / 'review.json'
        temporary = target.with_suffix('.tmp')
        temporary.write_text(encode(result), encoding='utf-8')
        temporary.replace(target)
        print('Review output:', target, flush=True)
    finally:
        ctx.store.close()


def main():
    if sys.version_info < (3, 9):
        raise SystemExit('Select a Python 3.9 or newer notebook kernel.')
    root = Path(__file__).resolve().parents[1]   # project root (scripts/..)
    sys.path.insert(0, str(root / 'src'))
    os.environ.setdefault('TESSDATA_PREFIX', str(root / 'vendor' / 'tessdata'))
    os.environ.setdefault('OMP_THREAD_LIMIT', '1')
    from mi.__main__ import main as run

    args = sys.argv[1:] or ['sync', '--limit', '12']
    state = root / 'var' / 'notebook-pilot'
    for index, arg in enumerate(args):
        if arg == '--state-dir' and index + 1 < len(args):
            state = Path(args[index + 1]).resolve()
        elif arg.startswith('--state-dir='):
            state = Path(arg.split('=', 1)[1]).resolve()
    commands = {'sync', 'run', 'collect', 'decisions', 'review', 'export',
                'insights', 'ocr-queue', 'ocr-approve', 'freeze'}
    if args[0] in commands and not any(arg == '--state-dir' or arg.startswith('--state-dir=') for arg in args):
        args = [args[0], '--state-dir', str(state), *args[1:]]
    result = 0 if args[0] == 'auto-approve' else run(args)
    if result == 0 and (args[0] == 'auto-approve' or
                       (args[0] == 'sync' and os.environ.get('MI_AUTO_APPROVE', '1') == '1')):
        from mi.pipeline import build_context, run_stage
        from mi.auto_review import held_reasons, run as auto_review
        ctx = build_context(False, state_dir=state)
        try:
            print('  auto-review DONE', auto_review(ctx), flush=True)
            held = held_reasons(ctx)
            if held:
                print('  auto-review HELD    ', ' '.join(f'{reason}={count}' for reason, count in held), flush=True)
            published = run_stage(ctx, 'publish')
            if published.error:
                raise RuntimeError(published.error)
        finally:
            ctx.store.close()
    if args[0] in {'sync', 'auto-approve'}:
        export_review(state)
        if result == 0:
            result = run(['export', '--state-dir', str(state), '--output', str(state / 'completed.json')])
            print('Completed export:', state / 'completed.json', flush=True)
            if result == 0:
                print('  delivery    START', flush=True)
                result = subprocess.run([
                    sys.executable, '-m', 'mi.publish.batch_files', '--state-dir', str(state),
                    '--edition', str(state / 'completed.json'), '--local-root', str(state / 'gold'),
                ], env=os.environ | {'PYTHONPATH': os.pathsep.join(
                    [str(root / 'src')] +
                    ([os.environ['PYTHONPATH']] if os.environ.get('PYTHONPATH') else [])
                )}).returncode
                print('  delivery    ' + ('DONE' if result == 0 else 'STOPPED'), state / 'gold', flush=True)
    return result


if __name__ == '__main__':
    raise SystemExit(main())
