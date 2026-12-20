"""User-enabled automatic review; technical failures remain unresolved."""
from collections import Counter

from mi.core.models import utcnow
from mi.integration import revise
from mi.research_insights import _prepare, locate

REVIEWER = 'auto-review-v1'
NOTE = 'Automatic approval requested by project owner; not a human business review.'
ALLOWED = {'analyst_approval_required', 'confirm_gross_net_and_portfolio',
           'confirm_source_definition_and_denominator', 'confirm_growth_comparison_period'}


def eligible(fact):
    return (fact.get('decision') == 'under_review' and not fact.get('reviewer')
            and fact.get('checks', {}).get('outcome') == 'Candidate'
            and not (set(fact.get('reasons', [])) - ALLOWED))


def run(ctx):
    counts = {'figures_approved': 0, 'figures_held': 0, 'insights_approved': 0, 'insights_held': 0}
    docs = {d.id: d for d in ctx.store.all_documents()}
    with ctx.store.transaction():
        for fact in ctx.store.records('verification_decisions'):
            if fact.get('decision') != 'under_review':
                continue
            if not eligible(fact) or fact.get('dictionary_version') != ctx.reference.dictionary_version:
                counts['figures_held'] += 1
                continue
            try:
                revise(ctx, fact['candidate_id'], fact['id'], 'approved', REVIEWER, NOTE, actor_kind='system')
            except ValueError:
                counts['figures_held'] += 1
                continue
            counts['figures_approved'] += 1
        prepared = {}
        for row in ctx.store.records('research_insights'):
            if row.get('status') != 'under_review':
                continue
            doc = docs.get(row.get('document_id'))
            if (not doc or row.get('reviewer') or row.get('file_version_id') != doc.file_version_id
                    or row.get('dictionary_version') != ctx.reference.dictionary_version):
                counts['insights_held'] += 1
                continue
            if doc.id not in prepared:
                prepared[doc.id] = _prepare(ctx, doc)
            evidence = prepared[doc.id]
            source = row.get('source', {})
            chunk = next((c for c in evidence[2] if c.id == row.get('chunk_id')), None) if evidence else None
            # Same quote standard as research_insights.validate(): formatting-only differences are tolerated.
            if (not chunk or not source.get('quote') or locate(chunk.text, source['quote']) is None
                    or source.get('page') != chunk.page_no or source.get('sha256') != evidence[0]['sha256']):
                counts['insights_held'] += 1
                continue
            updated = row | {'status': 'approved', 'approval_mode': 'automatic', 'reviewer': REVIEWER,
                             'reviewed_at': utcnow().isoformat(), 'review_reason': NOTE}
            ctx.store.put_record('research_insights', row['id'], updated)
            ctx.log.record('auto_review', row['id'], 'approved', NOTE, actor='system:' + REVIEWER)
            counts['insights_approved'] += 1
    return counts


def held_reasons(ctx, limit=8):
    """Why figures still wait for a person, most common first: [(reason, count)].

    A figure is held when a check did not pass (outcome Review/Exclude) or it carries a reason outside
    ALLOWED, e.g. a page read by OCR or the vision model, a competing value or a subject the checks could
    not resolve. Read-only; for the run log, so the held count says what a reviewer will meet."""
    tally = Counter()
    for fact in ctx.store.records('verification_decisions'):
        if fact.get('decision') != 'under_review' or fact.get('reviewer'):
            continue
        if fact.get('dictionary_version') != ctx.reference.dictionary_version:
            tally['dictionary_changed'] += 1
            continue
        outcome = fact.get('checks', {}).get('outcome')
        extra = sorted(set(fact.get('reasons', [])) - ALLOWED)
        if outcome != 'Candidate' and not extra:
            tally[f'outcome_{outcome or "missing"}'] += 1
        for reason in extra:
            tally[str(reason).replace(' ', '_')[:60]] += 1
    return tally.most_common(limit)
