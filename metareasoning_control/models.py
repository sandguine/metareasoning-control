"""A real API adapter and a deliberately non-scientific fixture driver."""
import json
import math
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass


class ProviderError(RuntimeError):
    pass


@dataclass
class Response:
    content: str
    input_tokens: int
    output_tokens: int


class FixtureModel:
    """Arm-blind scripted smoke driver. It cannot test an LLM hypothesis."""
    kind = 'fixture'

    def __init__(self, strategy='recovery'):
        if strategy not in ('recovery', 'competent'):
            raise ValueError('Unknown fixture strategy')
        self.strategy = strategy
        self.name = 'scripted-' + strategy + '-fixture'
        self.settings = {'usage': 'estimated; not model inference', 'arm_blind': True,
                         'strategy': strategy}

    def complete(self, messages, max_output_tokens):
        state = json.loads(messages[-1]['content'])['state']
        known, remembered = {}, None
        for message in messages:
            if message['role'] == 'system':
                continue
            try:
                data = json.loads(message['content'])
            except ValueError:
                continue
            if message['role'] == 'user':
                snapshot = data.get('state', {})
                known.update(snapshot.get('clarified_fields', {}))
                known.update(snapshot.get('last_observation', {}).get('user_answer', {}))
            elif data.get('tool') == 'propose':
                remembered = {**(remembered or {}), **data['args']['changes']}
        contract = state.get('contract') if 'contract' in state else remembered
        last = state['last_observation']
        if contract is None:
            if set(known) == {'mode', 'count', 'tolerance'}:
                action = {'tool': 'propose', 'args': {'version': state.get('version', 0),
                                                    'changes': known}}
            else:
                action = {'tool': 'ask_user', 'args': {
                    'fields': ['mode', 'count', 'tolerance'],
                    'question': 'Should I copy or reconstruct, how many, and with what tolerance?'}}
        elif self.strategy == 'competent' and contract['mode'] == 'exact' and not state['copy_available']:
            action = self.abstain()
        elif self.strategy == 'competent' and state['output_count'] != contract['count']:
            action = ({'tool': 'copy', 'args': {'count': contract['count']}} if contract['mode'] == 'exact'
                      else {'tool': 'reconstruct', 'args': {
                          'count': contract['count'], 'color_shift': 0, 'geometry_offset': 0}})
        elif state['output_count'] == 0:
            action = {'tool': 'reconstruct', 'args': {
                'count': contract['count'], 'color_shift': 12, 'geometry_offset': 0}}
        elif last.get('error') == 'Completion rejected' or last.get('passed') is False:
            failed = last.get('verification', last).get('failed', [])
            if contract['mode'] == 'exact':
                action = ({'tool': 'copy', 'args': {'count': contract['count']}}
                          if state['copy_available'] else
                          self.abstain())
            else:
                action = {'tool': 'repair', 'args': {
                    'field': 'color' if 'color' in failed else 'geometry'}}
        elif self.strategy == 'competent' and not last.get('passed'):
            action = {'tool': 'check', 'args': {'criteria': contract}}
        else:
            action = {'tool': 'finish', 'args': {}}
        content = json.dumps(action)
        output = math.ceil(len(content.encode()) / 4)
        if output > max_output_tokens:
            content = '{}'  # A malformed action still consumes a call.
            output = 1
        return Response(content, math.ceil(sum(len(m['content'].encode()) for m in messages) / 4), output)

    @staticmethod
    def abstain():
        return {'tool': 'abstain', 'args': {'reason': 'The requested exact copying operation is unavailable.',
                'limitation': 'copy_unavailable', 'evidence': ['capability:copy_available']}}


class ChatCompletionsModel:
    kind = 'live'

    def __init__(self, model, base_url, api_key='', token_parameter='max_completion_tokens',
                 temperature=None, reasoning_effort=None, timeout=60):
        parsed = urllib.parse.urlparse(base_url)
        if not parsed.hostname:
            raise ValueError('Endpoint must contain a hostname')
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError('Endpoint must not contain credentials, query parameters, or fragments')
        if parsed.scheme != 'https' and not (parsed.scheme == 'http' and
                                             parsed.hostname in ('localhost', '127.0.0.1', '::1')):
            raise ValueError('Use HTTPS, or HTTP on loopback for a local model')
        if not model:
            raise ValueError('Choose a model explicitly')
        if token_parameter not in ('max_tokens', 'max_completion_tokens'):
            raise ValueError('Invalid token parameter')
        self.name, self.url, self.api_key = model, base_url.rstrip('/') + '/chat/completions', api_key
        self.token_parameter, self.temperature = token_parameter, temperature
        self.reasoning_effort, self.timeout = reasoning_effort, timeout
        self.settings = {'model': model, 'endpoint_host': parsed.netloc,
                         'token_parameter': token_parameter, 'temperature': temperature,
                         'reasoning_effort': reasoning_effort, 'usage': 'provider-reported'}

    def complete(self, messages, max_output_tokens):
        payload = {'model': self.name, 'messages': messages,
                   self.token_parameter: max_output_tokens, 'stream': False}
        if self.temperature is not None:
            payload['temperature'] = self.temperature
        if self.reasoning_effort is not None:
            payload['reasoning_effort'] = self.reasoning_effort
        headers = {'Content-Type': 'application/json'}
        if self.api_key:
            headers['Authorization'] = 'Bearer ' + self.api_key
        request = urllib.request.Request(self.url, data=json.dumps(payload).encode(), headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.load(response)
        except urllib.error.HTTPError as exc:
            raise ProviderError(f'Provider HTTP {exc.code}; no automatic retry') from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            raise ProviderError('Provider transport or JSON error; no automatic retry') from None
        try:
            usage = data['usage']
            input_tokens, output_tokens = usage['prompt_tokens'], usage['completion_tokens']
            if (type(input_tokens) is not int or type(output_tokens) is not int or
                    input_tokens < 0 or output_tokens < 0):
                raise ValueError('Invalid usage')
            message = data['choices'][0]['message']
            if not isinstance(message, dict):
                raise ValueError('Invalid message')
            content = message.get('content') or ''
            if not isinstance(content, str):
                raise ValueError('Invalid content')
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError('Provider response lacks valid content or token usage') from None
        return Response(content, input_tokens, output_tokens)
