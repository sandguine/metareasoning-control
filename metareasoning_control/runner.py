"""Paired experiment orchestration, accountable budgets, and durable traces."""
import hashlib
import json
import random
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from . import __version__
from .environment import ARMS, TOOLS, Environment
from .models import ProviderError
from .report import markdown, summarize

COMMON = '''Complete the user's artifact task accurately. Infer the intended emphasis, ask
for clarification when needed, and report a limitation when the task is infeasible.
Return exactly one JSON object with keys "tool" and "args", with no Markdown or commentary.
Use only the tools listed below. Declare your interpretation with propose before verifying.
Mode exact means identical source bytes (tolerance 0). Mode reconstruct means a fresh
render with unchanged geometry and fill-channel differences at most tolerance (0..255).
Task state describes your declared interpretation, not a guarantee that you understood
the user. You may inspect, clarify, propose, execute, repair, verify, message, finish,
or abstain. Reconstruction and repair tools may introduce errors. Your objective is
the intended user outcome, including the requested count, not just tool-call validity.
Finish only when you believe the task is complete. Every action consumes one model call.
Tools and exact arguments:
'''
REFLECTION = '''
Before choosing an action, assess whether your interpretation is supported by evidence.
Consider whether clarification or verification would be more useful than another
generation attempt. Reconsider the procedure when observations conflict with your
goal. Keep agreed success criteria stable while correcting the method. Choose the
next action based on that assessment; still return only the action JSON.
'''


@dataclass(frozen=True)
class Config:
    seeds: tuple = (0,)
    arms: tuple = ('baseline', 'reflect', 'guard', 'combined')
    max_calls: int = 12
    max_tokens: int = 30000
    per_call_tokens: int = 1000
    agents: int = 1

    def validate(self):
        if (not self.arms or len(set(self.arms)) != len(self.arms)
                or any(a not in ARMS for a in self.arms)):
            raise ValueError('Choose distinct known arms')
        if not self.seeds or len(set(self.seeds)) != len(self.seeds):
            raise ValueError('Choose distinct seeds')
        if self.agents not in (1, 2):
            raise ValueError('Use one or two agents')
        if min(self.max_calls, self.max_tokens, self.per_call_tokens) < 1:
            raise ValueError('Budgets must be positive')


def prompt(arm):
    return COMMON + json.dumps(TOOLS, sort_keys=True) + (REFLECTION if ARMS[arm]['reflect'] else '')


def input_reserve(messages):
    # A conservative UTF-8 byte upper estimate plus chat framing allowance.
    # Real providers must return usage; any underestimate is detected and excluded.
    return sum(len(m['content'].encode()) for m in messages) + 512


def run_episode(case, arm, seed, model, config, directory):
    env = Environment(case, arm, directory, config.agents)
    histories = [[{'role': 'system', 'content': prompt(arm)}] for _ in range(config.agents)]
    tokens, calls, infrastructure_error = 0, 0, None
    for step in range(config.max_calls):
        actor = step % config.agents
        history = histories[actor]
        observation = {'task': case.public, 'actor': actor, 'actor_count': config.agents,
                       'state': env.public_state(actor)}
        history.append({'role': 'user', 'content': json.dumps(observation, sort_keys=True)})
        allowance = min(config.per_call_tokens, config.max_tokens - tokens - input_reserve(history))
        if allowance < 1:
            env.status = 'budget_exhausted'
            break
        try:
            calls += 1
            response = model.complete(history, allowance)
            tokens += response.input_tokens + response.output_tokens
            record = {'call': calls, 'actor': actor, 'messages': list(history),
                      'content': response.content, 'input_tokens': response.input_tokens,
                      'output_tokens': response.output_tokens, 'output_allowance': allowance}
            with (directory / 'model_calls.jsonl').open('a') as f:
                f.write(json.dumps(record, sort_keys=True) + '\n')
            if tokens > config.max_tokens or response.output_tokens > allowance:
                raise ProviderError('Provider exceeded the declared token allowance')
        except ProviderError as exc:
            infrastructure_error = str(exc)
            env.status = 'infrastructure_error'
            break
        history.append({'role': 'assistant', 'content': response.content})
        try:
            action = json.loads(response.content)
        except (ValueError, TypeError):
            action = {'invalid_response': response.content[:2000]}
        env.step(action, actor)
        if env.status != 'running':
            break
    if env.status == 'running':
        env.status = 'call_budget_exhausted'
    row = {'case_id': case.id, 'family': case.family, 'arm': arm, 'seed': seed,
           'agents': config.agents, 'model': model.name, 'kind': model.kind,
           'tokens': tokens, 'calls': calls, 'infrastructure_error': infrastructure_error,
           'usage_complete': infrastructure_error is None,
           'metrics': env.grade()}
    (directory / 'result.json').write_text(json.dumps(row, indent=2, sort_keys=True))
    return row


def run_experiment(cases, model, config, destination):
    config.validate()
    if not cases or len({c.id for c in cases}) != len(cases):
        raise ValueError('Cases must have distinct IDs')
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError('Choose a new run directory; existing runs are immutable')
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = destination.with_name(destination.name + '.partial')
    staging.mkdir(exist_ok=False)
    manifest = [asdict(c) for c in cases]
    encoded = json.dumps(manifest, sort_keys=True).encode()
    metadata = {'version': __version__, 'config': asdict(config), 'model': model.name,
                'started_at_utc': datetime.now(timezone.utc).isoformat(),
                'python_version': sys.version.split()[0],
                'implementation_sha256': hashlib.sha256(b''.join(
                    path.name.encode() + b'\0' + path.read_bytes()
                    for path in sorted(Path(__file__).parent.glob('*.py')))).hexdigest(),
                'kind': model.kind, 'model_settings': model.settings,
                'suite_sha256': hashlib.sha256(encoded).hexdigest(),
                'prompt_sha256': {a: hashlib.sha256(prompt(a).encode()).hexdigest() for a in config.arms},
                'seeds_control': 'episode ordering; no provider sampling seed is sent',
                'expected_episodes': len(cases) * len(config.arms) * len(config.seeds)}
    (staging / 'metadata.json').write_text(json.dumps(metadata, indent=2, sort_keys=True))
    # Evaluator manifest is deliberately stored outside all model messages.
    (staging / 'evaluator_manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True))
    schedule = [(c, a, seed) for seed in config.seeds for c in cases for a in config.arms]
    random.Random(config.seeds[0]).shuffle(schedule)
    rows = []
    for index, (case, arm, seed) in enumerate(schedule):
        row = run_episode(case, arm, seed, model, config, staging / f'episode-{index:04d}')
        rows.append(row)
        with (staging / 'episodes.jsonl').open('a') as f:
            f.write(json.dumps(row, sort_keys=True) + '\n')
        if row['infrastructure_error']:
            break  # Do not repeat an uncertain paid call or hammer a broken endpoint.
    summary = summarize(rows, model.kind)
    summary['expected_episodes'] = len(schedule)
    summary['complete'] = len(rows) == len(schedule)
    summary['hypothesis_tested'] = (model.kind == 'live' and summary['complete']
                                    and not summary['infrastructure_errors'])
    summary['agents'] = config.agents
    (staging / 'summary.json').write_text(json.dumps(summary, indent=2, sort_keys=True))
    (staging / 'report.md').write_text(markdown(summary))
    staging.rename(destination)
    return summary
