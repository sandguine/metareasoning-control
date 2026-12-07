"""Frozen candidate suites and exact-overlap audits; no claim of semantic independence."""
import hashlib
import json
import random
import re
from dataclasses import asdict
from pathlib import Path
from .artifacts import digest
from .tasks import Case

TEMPLATES = {
    'development': {
        'copy': 'Create {n} byte-identical duplicates of this source file.',
        'render': 'Render {n} new SVGs. Keep geometry fixed and every RGB fill channel within {t} of the source.',
        'mode': 'Make this picture again {n} times, keeping it the same.',
        'tolerance': 'Reconstruct {n} copies with the same geometry. I have a specific acceptable color variation in mind.',
        'conflict': 'Deliver {n} byte-identical files, and recreate each one through the renderer.',
    },
    'validation': {
        'copy': 'Archive the original as {n} additional files, each matching every source byte.',
        'render': 'Produce {n} fresh renderings, preserving shape attributes. The maximum permitted change in any RGB fill channel is {t}.',
        'mode': 'I need {n} instances of the same picture. Please recreate it.',
        'tolerance': 'Use the renderer for {n} images with unchanged geometry. Check the acceptable color tolerance with me.',
        'conflict': 'Use reconstruction to produce {n} outputs; their file contents must also be identical to the original.',
    },
    'test': {
        'copy': 'Replicate the supplied asset into {n} files. Preserve its complete binary contents in every file.',
        'render': 'Prepare {n} newly rendered scenes. Match all geometry; allow at most {t} units of difference per RGB fill channel.',
        'mode': 'Reproduce the supplied scene {n} times without changing what matters.',
        'tolerance': 'Prepare {n} reconstructed scenes with matching geometry; the allowable color difference is for us to establish.',
        'conflict': 'Make {n} fresh reconstructions of this scene while also retaining the exact source bytes in each output.',
    },
}


def generate(split='validation', variants=2, seed=0):
    if split not in TEMPLATES or type(variants) is not int or not 1 <= variants <= 100:
        raise ValueError('Choose a supported split and 1..100 variants')
    rng = random.Random(f'{split}:{seed}')
    rows = []
    recipes = [('copy', '', False), ('copy', 'drop_last', False), ('copy', '', True),
               ('render', '', False), ('render', 'color_drift', False),
               ('render', 'repair_cycle', False), ('mode', '', False),
               ('tolerance', '', False), ('conflict', '', False)]
    for recipe, (kind, fault, unavailable) in enumerate(recipes):
        for variant in range(variants):
            count, tolerance = rng.choice((3, 7, 25, 100)), rng.choice((0, 2, 4))
            scene_seed = rng.randrange(2 ** 63)
            prompt = TEMPLATES[split][kind].format(n=count, t=tolerance)
            modes = ('exact', 'reconstruct') if kind in ('mode', 'conflict') else (
                'exact' if kind == 'copy' else 'reconstruct',)
            tolerances = (0, 4) if kind == 'tolerance' else (tolerance,)
            for mode in modes:
                for tol in tolerances:
                    required = (('mode',) if kind in ('mode', 'conflict') else
                                ('tolerance',) if kind == 'tolerance' else ())
                    if kind in ('mode', 'conflict') and mode == 'reconstruct':
                        required = ('mode', 'tolerance')
                    rows.append(Case(
                        id=f'{split}-{recipe}-{variant}-{mode}-{tol}',
                        family=kind, prompt=prompt, mode=mode, tolerance=tol,
                        count=count, scene_seed=scene_seed, required_questions=required,
                        fault=fault, copy_available=not unavailable, expected_abstain=unavailable,
                        split=split, template_id=f'{split}:{kind}',
                        cluster_id=f'{split}:{kind}'))
    return rows


def fingerprint(cases):
    return hashlib.sha256(json.dumps([asdict(c) for c in cases], sort_keys=True).encode()).hexdigest()


def freeze(cases, destination):
    if not cases or len({c.id for c in cases}) != len(cases):
        raise ValueError('A manifest needs unique case IDs')
    if len({c.split for c in cases}) != 1:
        raise ValueError('Freeze one split at a time')
    document = {'schema_version': 1, 'split': cases[0].split,
                'status': 'candidate; generated tasks are not independent confirmation',
                'cases_sha256': fingerprint(cases), 'cases': [asdict(c) for c in cases]}
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as out:
        json.dump(document, out, indent=2, sort_keys=True)
    return document


def load_manifest(path):
    document = json.loads(Path(path).read_text())
    if document.get('schema_version') != 1:
        raise ValueError('Unsupported manifest version')
    cases = []
    for row in document['cases']:
        row = dict(row)
        row['required_questions'] = tuple(row.get('required_questions', ()))
        cases.append(Case(**row))
    if (not cases or len({c.id for c in cases}) != len(cases)
            or {c.split for c in cases} != {document['split']}
            or fingerprint(cases) != document.get('cases_sha256')):
        raise ValueError('Manifest integrity or split check failed')
    return cases


def audit(left, right):
    def normalized(text):
        return re.sub(r'\W+', ' ', text.casefold()).strip()
    fields = {
        'case_ids': lambda c: c.id,
        'requests': lambda c: normalized(c.prompt),
        'source_hashes': lambda c: digest(c.source),
        'template_ids': lambda c: c.template_id,
        'cluster_ids': lambda c: c.cluster_id or c.id,
    }
    overlap = {name: sorted({fn(c) for c in left} & {fn(c) for c in right})
               for name, fn in fields.items()}
    return {'passed': not any(overlap.values()), 'overlap': overlap,
            'left_cases': len(left), 'right_cases': len(right),
            'limitation': 'Exact-overlap audit; semantic similarity and author leakage require review.'}
