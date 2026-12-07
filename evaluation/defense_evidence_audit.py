"""Measure reference-article coverage only in the context the application actually saw."""
from __future__ import annotations

import re
import unicodedata

from evaluation.defense_validation import LAWS


def instrument_key(value):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFC',str(value or ''))).strip().casefold()


NUMBERS = {instrument_key(title):instrument_key(number) for _,title,number,_ in LAWS}
NUMBERS['bộ luật lao động'] = '45/2019/qh14'


def reference_pairs(refs):
    return {(NUMBERS.get(instrument_key(r.get('law_id')),instrument_key(r.get('document') or r.get('law_id'))),
             str(r.get('article_id',r.get('article')))) for r in refs}


def context_pairs(raw):
    context=raw.get('legal_context') or ''
    result=set()
    # The production formatter exposes source IDs and instrument identities, not internal paths.
    for match in re.finditer(r'\[L\d+\]\s*\[([^\]|]+)(?:\|[^\]]*)?\]\s*([\s\S]*?)(?=\n\s*\[L\d+\]|\Z)',context):
        body=match[2].strip()
        article=re.search(r'\bĐiều\s+(\d+)\s*[.:]',body,re.I)
        if article and len(body[article.end():].strip())>40:
            result.add((instrument_key(match[1]),article[1]))
    for evidence in raw.get('legal_evidence') or []:
        number=instrument_key(evidence.get('doc_number'))
        if not number:
            continue
        paths=[evidence.get('path'),*(evidence.get('evidence_paths') or [])]
        for path in paths:
            if not path or path not in context:
                continue
            article=re.search(r'(?:^|\.)D(\d+)(?:\.|$)',path,re.I)
            if article:
                result.add((number,article[1]))
    return result


def coverage(raw, refs):
    expected=reference_pairs(refs)
    actual=context_pairs(raw)
    found=expected & actual
    return {'reference_count':len(expected),'found_count':len(found),
        'any_reference_found':bool(found),'all_references_found':bool(expected) and found==expected,
        'reference_coverage':len(found)/len(expected) if expected else None,
        'expected':sorted(expected),'actual':sorted(actual),'missing':sorted(expected-actual)}
