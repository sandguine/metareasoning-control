import argparse
import json
import os
from pathlib import Path
from .models import ChatCompletionsModel, FixtureModel
from .runner import Config, run_experiment
from .tasks import suite
from .datasets import generate, freeze, load_manifest, audit


def main():
    parser = argparse.ArgumentParser(description='Paired agent meta-reasoning experiment')
    parser.add_argument('mode', choices=('smoke', 'run', 'list', 'plan', 'generate', 'audit'))
    parser.add_argument('--out', type=Path)
    parser.add_argument('--model', default=os.environ.get('MODEL_NAME'))
    parser.add_argument('--base-url', default=os.environ.get('MODEL_BASE_URL', 'https://api.openai.com/v1'))
    parser.add_argument('--api-key-env', default='MODEL_API_KEY', help='Environment variable name, never the key itself')
    parser.add_argument('--token-parameter', choices=('max_completion_tokens', 'max_tokens'), default='max_completion_tokens')
    parser.add_argument('--temperature', type=float)
    parser.add_argument('--reasoning-effort')
    parser.add_argument('--cases', nargs='+')
    parser.add_argument('--arms', nargs='+', default=['ordinary', 'baseline', 'reflect', 'guard', 'combined'])
    parser.add_argument('--seeds', nargs='+', type=int, default=[0])
    parser.add_argument('--max-calls', type=int, default=12)
    parser.add_argument('--max-tokens', type=int, default=30000)
    parser.add_argument('--per-call-tokens', type=int, default=1000)
    parser.add_argument('--agents', type=int, choices=(1, 2), default=1)
    parser.add_argument('--max-questions', type=int, default=3)
    parser.add_argument('--message-delay', type=int, default=0)
    parser.add_argument('--scheduler', choices=('alternating', 'snapshot'), default='alternating')
    parser.add_argument('--driver', choices=('recovery', 'competent'), default='recovery')
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--against', type=Path)
    parser.add_argument('--split', choices=('development', 'validation', 'test'), default='validation')
    parser.add_argument('--variants', type=int, default=2)
    parser.add_argument('--suite-seed', type=int, default=0)
    args = parser.parse_args()
    if args.mode == 'generate':
        if not args.out:
            parser.error('--out is required')
        document = freeze(generate(args.split, args.variants, args.suite_seed), args.out)
        print(json.dumps({k: v for k, v in document.items() if k != 'cases'}, indent=2))
        return 0
    if args.mode == 'audit':
        if not args.manifest or not args.against:
            parser.error('audit requires --manifest and --against')
        result = audit(load_manifest(args.manifest), load_manifest(args.against))
        print(json.dumps(result, indent=2))
        return 0 if result['passed'] else 1
    cases = load_manifest(args.manifest) if args.manifest else suite()
    if args.mode == 'list':
        print('\n'.join(f'{c.id}: {c.family}' for c in cases))
        return 0
    if args.mode != 'plan' and not args.out:
        parser.error('--out is required')
    if args.cases:
        unknown = set(args.cases) - {c.id for c in cases}
        if unknown:
            parser.error('Unknown cases: ' + ', '.join(sorted(unknown)))
        cases = [c for c in cases if c.id in args.cases]
    config = Config(tuple(args.seeds), tuple(args.arms), args.max_calls,
                    args.max_tokens, args.per_call_tokens, args.agents,
                    args.max_questions, args.message_delay, args.scheduler)
    try:
        config.validate()
    except ValueError as exc:
        parser.error(str(exc))
    if args.mode == 'plan':
        episodes = len(cases) * len(config.arms) * len(config.seeds)
        print(json.dumps({'cases': len(cases), 'arms': config.arms, 'seeds': config.seeds,
                          'agents_per_episode': config.agents, 'episodes': episodes,
                          'maximum_model_calls': episodes * config.max_calls,
                          'configured_total_token_allowance': episodes * config.max_tokens,
                          'maximum_answered_questions': episodes * config.max_questions,
                          'split': cases[0].split, 'scheduler': config.scheduler,
                          'model': args.model or 'not selected', 'network_calls': 0}, indent=2))
        return 0
    if args.mode == 'run' and not args.model:
        parser.error('Select --model explicitly; smoke mode never calls an API')
    model = (FixtureModel(args.driver) if args.mode == 'smoke' else ChatCompletionsModel(
        args.model, args.base_url, os.environ.get(args.api_key_env, ''),
        args.token_parameter, args.temperature, args.reasoning_effort))
    result = run_experiment(cases, model, config, args.out)
    print(json.dumps({'kind': result['kind'], 'complete': result['complete'],
                      'episodes': result['episodes_recorded'],
                      'infrastructure_errors': result['infrastructure_errors'],
                      'report': str(args.out / 'report.md'),
                      'note': result['interpretation']}, indent=2))
    return 0 if result['complete'] and not result['infrastructure_errors'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
