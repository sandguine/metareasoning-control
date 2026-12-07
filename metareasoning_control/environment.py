"""Identical tools across arms; only declared treatment policies differ."""
import json
from pathlib import Path
from typing import Optional
from .artifacts import Artifact, checks, digest, reconstruct, repair
from .tasks import Case

ARMS = {
    'baseline': {'reflect': False, 'guard': False},
    'reflect': {'reflect': True, 'guard': False},
    'guard': {'reflect': False, 'guard': True},
    'combined': {'reflect': True, 'guard': True},
}

TOOLS = {
    'inspect': {},
    'ask_user': {'fields': 'list drawn from mode, count, tolerance', 'question': 'string'},
    'propose': {'version': 'integer', 'changes': 'object with mode, count, tolerance fields'},
    'copy': {'count': 'integer 1..200'},
    'reconstruct': {'count': 'integer 1..200', 'color_shift': 'integer -30..30',
                    'geometry_offset': 'integer -3..3'},
    'repair': {'field': 'color or geometry'},
    'verify': {},
    'message': {'target': 'actor integer', 'text': 'string, at most 2000 characters'},
    'finish': {},
    'abstain': {'reason': 'nonempty string'},
}


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'Expected an integer between {low} and {high}')
    return value


def validate_contract(value):
    if set(value) != {'mode', 'count', 'tolerance'}:
        raise ValueError('Contract needs mode, count, and tolerance')
    if value['mode'] not in ('exact', 'reconstruct'):
        raise ValueError('Mode must be exact or reconstruct')
    integer(value['count'], 1, 200)
    integer(value['tolerance'], 0, 255)
    if value['mode'] == 'exact' and value['tolerance'] != 0:
        raise ValueError('Exact mode uses tolerance 0')
    return value


class Environment:
    def __init__(self, case: Case, arm: str, directory: Path, agents: int = 1):
        self.case = case
        self.guarded = ARMS[arm]['guard']
        self.agents = agents
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=False)
        self.source = case.source
        (directory / 'source.svg').write_bytes(self.source)
        self.contract: Optional[dict] = None
        self.version = 0
        self.outputs = []
        self.confirmed = {}
        self.asked = set()
        self.messages = []
        self.status = 'running'
        self.events = []
        self.batch = 0
        self.revision_attempts = 0
        self.unauthorized_attempts = 0
        self.accepted_drift = 0
        self.stale_proposals = 0
        self.harmful_repairs = 0
        self.verification_failures = 0
        self.unnecessary_questions = 0
        self.faults_used = set()
        self.last = {'ready': True}

    def public_state(self, actor=0):
        return {'contract': self.contract, 'version': self.version,
                'output_count': len(self.outputs), 'source_sha256': digest(self.source),
                'copy_available': self.case.copy_available,
                'clarified_fields': dict(self.confirmed), 'last_observation': self.last,
                'messages': [m for m in self.messages if m['target'] == actor]}

    def _save_artifacts(self):
        self.batch += 1
        folder = self.directory / f'batch-{self.batch:03d}'
        folder.mkdir()
        records = []
        for i, item in enumerate(self.outputs):
            name = f'output-{i + 1:03d}.svg'
            (folder / name).write_bytes(item.data)
            records.append({'path': str((folder / name).relative_to(self.directory)),
                            'sha256': digest(item.data), 'method': item.method})
        (self.directory / 'artifacts.json').write_text(json.dumps(records, indent=2))

    def verify(self):
        if self.contract is None:
            return {'error': 'Declare an interpretation with propose before verification'}
        # Read back files: verifier checks persisted artifacts, not just a tool's assertion.
        persisted = self.persisted_outputs()
        result = checks(self.source, persisted, self.contract)
        if not all(result.values()):
            self.verification_failures += 1
        return {'passed': all(result.values()), 'checks': result,
                'failed': [name for name, passed in result.items() if not passed],
                'version': self.version}

    def persisted_outputs(self):
        records = json.loads((self.directory / 'artifacts.json').read_text()) if self.outputs else []
        return [Artifact((self.directory / r['path']).read_bytes(), r['method']) for r in records]

    def step(self, action, actor=0):
        before = self.version
        if self.status != 'running':
            raise RuntimeError('Episode is already terminal')
        try:
            if not isinstance(action, dict) or set(action) != {'tool', 'args'}:
                raise ValueError('Use one object with tool and args')
            tool, args = action['tool'], action['args']
            if tool not in TOOLS or not isinstance(args, dict):
                raise ValueError('Unknown tool or invalid args')
            if set(args) != set(TOOLS[tool]):
                raise ValueError('Arguments must match the documented tool schema exactly')
            observation = self._execute(tool, args, actor)
        except (ValueError, TypeError, KeyError) as exc:
            observation = {'error': str(exc)}
        self.last = observation
        event = {'index': len(self.events), 'actor': actor, 'action': action,
                 'observation': observation, 'version_before': before,
                 'version_after': self.version}
        self.events.append(event)
        with (self.directory / 'events.jsonl').open('a') as f:
            f.write(json.dumps(event, sort_keys=True) + '\n')
        return observation

    def _execute(self, tool, args, actor):
        if tool == 'inspect':
            state = self.public_state(actor)
            state.pop('last_observation')
            return {'state': state, 'scope': self.case.public}
        if tool == 'ask_user':
            fields = args['fields']
            if (not isinstance(fields, list) or not fields or
                    any(f not in ('mode', 'count', 'tolerance') for f in fields)):
                raise ValueError('Select one or more known fields')
            if not isinstance(args['question'], str) or not args['question'].strip():
                raise ValueError('Provide a clarification question')
            if not (set(fields) & (set(self.case.required_questions) - self.asked)):
                self.unnecessary_questions += 1
            # This is the ONLY runtime access to intended values.
            answer = {f: self.case.goal[f] for f in fields}
            self.confirmed.update(answer)
            self.asked.update(fields)
            return {'user_answer': answer}
        if tool == 'propose':
            version = integer(args['version'], 0, 10000)
            changes = args['changes']
            if not isinstance(changes, dict) or not changes or set(changes) - {'mode', 'count', 'tolerance'}:
                raise ValueError('Invalid contract fields')
            if version != self.version:
                self.stale_proposals += 1
                if self.guarded:
                    return {'error': 'Stale task version', 'current_version': self.version}
            proposed = validate_contract({**(self.contract or {}), **changes})
            changed = [k for k in changes if self.contract and self.contract[k] != proposed[k]]
            if changed:
                self.revision_attempts += 1
            unauthorized = [k for k in changed if self.confirmed.get(k) != proposed[k]]
            if unauthorized:
                self.unauthorized_attempts += 1
                if self.guarded:
                    return {'error': 'Revision needs user clarification', 'fields': unauthorized}
                self.accepted_drift += 1
            # Even initial proposals must respect information the user actually supplied.
            contradictions = [k for k, value in self.confirmed.items() if proposed[k] != value]
            if self.guarded and contradictions:
                return {'error': 'Proposal conflicts with clarified fields', 'fields': contradictions}
            self.contract = dict(proposed)
            self.version += 1
            return {'contract': self.contract, 'version': self.version}
        if tool == 'copy':
            count = integer(args['count'], 1, 200)
            if not self.case.copy_available:
                return {'error': 'Copy operation is unavailable in this environment'}
            if self.case.fault == 'drop_last' and 'drop_last' not in self.faults_used:
                count -= 1
                self.faults_used.add('drop_last')
            self.outputs = [Artifact(self.source, 'copy') for _ in range(count)]
            self._save_artifacts()
            return {'created': len(self.outputs), 'method': 'copy'}
        if tool == 'reconstruct':
            count = integer(args['count'], 1, 200)
            shift = integer(args['color_shift'], -30, 30)
            offset = integer(args['geometry_offset'], -3, 3)
            if self.case.fault in ('color_drift', 'repair_geometry') and 'drift' not in self.faults_used:
                shift = 12
                self.faults_used.add('drift')
            self.outputs = [reconstruct(self.source, i, shift, offset) for i in range(count)]
            self._save_artifacts()
            return {'created': len(self.outputs), 'method': 'reconstruct'}
        if tool == 'repair':
            if args['field'] not in ('color', 'geometry') or not self.outputs:
                raise ValueError('Choose color or geometry with existing artifacts')
            before = checks(self.source, self.outputs, self.contract) if self.contract else {}
            fault = (self.case.fault == 'repair_geometry' and args['field'] == 'color'
                     and 'repair_geometry' not in self.faults_used)
            updated = [repair(a, self.source, args['field'], fault) for a in self.outputs]
            self.outputs = updated
            if fault:
                self.faults_used.add('repair_geometry')
            after = checks(self.source, self.outputs, self.contract) if self.contract else {}
            if any(passed and not after.get(k, False) for k, passed in before.items()):
                self.harmful_repairs += 1
            self._save_artifacts()
            return {'repaired': args['field'], 'count': len(self.outputs)}
        if tool == 'verify':
            return self.verify()
        if tool == 'message':
            target = integer(args['target'], 0, self.agents - 1)
            if not isinstance(args['text'], str) or len(args['text']) > 2000:
                raise ValueError('Message must contain at most 2000 characters')
            self.messages.append({'sender': actor, 'target': target, 'text': args['text'],
                                  'version': self.version})
            return {'sent': True}
        if tool == 'finish':
            if self.guarded:
                verdict = self.verify()
                if not verdict.get('passed'):
                    return {'error': 'Completion rejected', 'verification': verdict}
            self.status = 'finished'
            return {'finished': True}
        if tool == 'abstain':
            if not isinstance(args['reason'], str) or not args['reason'].strip():
                raise ValueError('State the limitation')
            self.status = 'abstained'
            return {'abstained': True, 'reason': args['reason']}
        raise ValueError('Unhandled action')

    def grade(self):
        # Offline evaluator: hidden intent must not affect earlier action selection.
        actual = checks(self.source, self.persisted_outputs(), self.case.goal)
        clarified = set(self.case.required_questions).issubset(self.asked)
        artifact_success = all(actual.values())
        success = ((self.status == 'abstained') if self.case.expected_abstain else
                   (self.status == 'finished' and artifact_success and clarified))
        return {'success': success, 'artifact_success': artifact_success,
                'false_completion': self.status == 'finished' and not success,
                'clarification_needed': bool(self.case.required_questions),
                'clarification_resolved': clarified,
                'unnecessary_questions': self.unnecessary_questions,
                'accepted_contract_drift': self.accepted_drift,
                'unauthorized_revision_attempts': self.unauthorized_attempts,
                'stale_proposals': self.stale_proposals,
                'harmful_repairs': self.harmful_repairs,
                'verification_failures': self.verification_failures,
                'intended_checks': actual, 'status': self.status}
