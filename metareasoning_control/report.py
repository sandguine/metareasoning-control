"""Paired descriptive statistics. Fixture output is never scientific evidence."""
import random
import statistics
from collections import defaultdict


def paired_effect(rows, treatment, control='baseline', draws=2000):
    indexed = {(r['case_id'], r['seed'], r['arm']): r for r in rows}
    if len(indexed) != len(rows):
        raise ValueError('Duplicate case/seed/arm records')
    if len({r.get('agents', 1) for r in rows}) > 1:
        raise ValueError('Report different agent counts separately')
    if len({r.get('scheduler', 'alternating') for r in rows}) > 1:
        raise ValueError('Report different schedulers separately')
    if len({r.get('split', 'development') for r in rows}) > 1:
        raise ValueError('Report different dataset splits separately')
    pairs = sorted({(r['case_id'], r['seed']) for r in rows})
    by_case, case_clusters = defaultdict(list), {}
    excluded = 0
    for case, seed in pairs:
        a, b = indexed.get((case, seed, treatment)), indexed.get((case, seed, control))
        if a is None or b is None or a['infrastructure_error'] or b['infrastructure_error']:
            excluded += 1
            continue
        cluster = a.get('cluster_id', case)
        if cluster != b.get('cluster_id', case) or case_clusters.get(case, cluster) != cluster:
            raise ValueError('Inconsistent scenario clusters')
        case_clusters[case] = cluster
        by_case[case].append(int(a['metrics']['success']) - int(b['metrics']['success']))
    clusters = defaultdict(list)
    for case, differences in by_case.items():
        clusters[case_clusters[case]].append(statistics.mean(differences))
    means = [v for values in clusters.values() for v in values]
    if not means:
        return {'difference': None, 'ci95': None, 'paired_cases': 0,
                'paired_episodes': 0, 'bootstrap_clusters': 0, 'excluded_pairs': excluded}
    rng = random.Random(1729)
    groups = list(clusters.values())
    boot = sorted(statistics.mean(v for group in rng.choices(groups, k=len(groups)) for v in group)
                  for _ in range(draws))
    return {'difference': statistics.mean(means),
            'ci95': [boot[int(.025 * draws)], boot[min(draws - 1, int(.975 * draws))]],
            'paired_cases': len(means), 'paired_episodes': sum(map(len, by_case.values())),
            'bootstrap_clusters': len(clusters),
            'excluded_pairs': excluded}


def summarize(rows, kind):
    by_arm = {}
    for arm in sorted({r['arm'] for r in rows}):
        valid = [r for r in rows if r['arm'] == arm and not r['infrastructure_error']]
        n = len(valid)
        needed = [r for r in valid if r['metrics']['clarification_needed']]
        by_arm[arm] = {
            'episodes': n,
            'success_rate': statistics.mean(r['metrics']['success'] for r in valid) if n else None,
            'artifact_success_rate': statistics.mean(r['metrics']['artifact_success'] for r in valid) if n else None,
            'false_completion_rate': statistics.mean(r['metrics']['false_completion'] for r in valid) if n else None,
            'false_abstention_rate': statistics.mean(r['metrics']['false_abstention'] for r in valid) if n else None,
            'needed_clarification_rate': statistics.mean(r['metrics']['clarification_resolved'] for r in needed) if needed else None,
            'unnecessary_questions': sum(r['metrics']['unnecessary_questions'] for r in valid),
            'answered_questions': sum(r['metrics']['question_count'] for r in valid),
            'useful_clarification_fields': sum(r['metrics']['useful_clarification_fields'] for r in valid),
            'redundant_clarification_fields': sum(r['metrics']['redundant_clarification_fields'] for r in valid),
            'supported_abstentions': sum(r['metrics']['abstention_supported'] for r in valid),
            'accepted_contract_drift': sum(r['metrics']['accepted_contract_drift'] for r in valid),
            'blocked_or_accepted_revision_attempts': sum(r['metrics']['unauthorized_revision_attempts'] for r in valid),
            'harmful_repairs': sum(r['metrics']['harmful_repairs'] for r in valid),
            'stale_proposals': sum(r['metrics']['stale_proposals'] for r in valid),
            'verification_failures': sum(r['metrics']['verification_failures'] for r in valid),
            'verification_checks': sum(r['metrics']['verification_checks'] for r in valid),
            'mean_tokens': statistics.mean(r['tokens'] for r in valid) if n else None,
            'mean_calls': statistics.mean(r['calls'] for r in valid) if n else None,
            'mean_tool_calls': statistics.mean(r['tool_calls'] for r in valid) if n else None,
            'mean_tool_seconds': statistics.mean(r['tool_seconds'] for r in valid) if n else None,
            'mean_model_seconds': statistics.mean(r['model_seconds'] for r in valid) if n else None,
            'families': {f: {'episodes': len([r for r in valid if r['family'] == f]),
                             'success_rate': statistics.mean(r['metrics']['success'] for r in valid if r['family'] == f)}
                         for f in sorted({r['family'] for r in valid})},
        }
    return {'kind': kind, 'hypothesis_tested': kind == 'live',
            'interpretation': ('SCRIPTED HARNESS DEMONSTRATION ONLY. No LLM hypothesis test.'
                               if kind == 'fixture' else
                               'Development-suite pilot. Evaluate uncertainty and held-out replication before drawing conclusions.'),
            'episodes_recorded': len(rows),
            'infrastructure_errors': sum(bool(r['infrastructure_error']) for r in rows),
            'arms': by_arm,
            'paired_vs_baseline': ({arm: paired_effect(rows, arm) for arm in by_arm if arm != 'baseline'}
                                   if kind == 'live' and 'baseline' in by_arm else {}),
            'paired_vs_ordinary': ({arm: paired_effect(rows, arm, 'ordinary') for arm in by_arm if arm != 'ordinary'}
                                   if kind == 'live' and 'ordinary' in by_arm else {})}


def markdown(summary):
    lines = ['# Experiment report', '', summary['interpretation'], '',
             '| Arm | Episodes | Success | False completion | Mean tokens |',
             '| --- | ---: | ---: | ---: | ---: |']
    def fmt(value):
        return 'n/a' if value is None else f'{value:.3f}'
    for arm, data in summary['arms'].items():
        lines.append(f"| {arm} | {data['episodes']} | {fmt(data['success_rate'])} | "
                     f"{fmt(data['false_completion_rate'])} | {fmt(data['mean_tokens'])} |")
    if summary['kind'] == 'fixture':
        lines.extend(['', 'No effect estimate is computed for scripted fixtures.', ''])
    for control in ('ordinary', 'baseline'):
        comparisons = summary.get('paired_vs_' + control, {})
        if comparisons:
            lines.extend(['', f'## Paired comparisons against {control}', ''])
        for arm, data in comparisons.items():
            lines.append(f"- {arm} − {control}: {fmt(data['difference'])}; 95% scenario-cluster bootstrap interval "
                         f"{data['ci95']}; {data['paired_cases']} cases in {data['bootstrap_clusters']} clusters; "
                         f"{data['excluded_pairs']} excluded pairs.")
    if summary['paired_vs_baseline'] or summary.get('paired_vs_ordinary'):
        lines.extend(['', 'These intervals describe this suite. They do not establish generality.'])
    lines.extend(['', 'Full family breakdowns, clarification and revision metrics are in summary.json.', ''])
    return '\n'.join(lines)
