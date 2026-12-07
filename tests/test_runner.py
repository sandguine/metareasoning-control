import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from metareasoning_control.models import ChatCompletionsModel, FixtureModel, ProviderError, Response
from metareasoning_control.runner import Config, prompt, run_episode, run_experiment
from metareasoning_control.tasks import suite
from metareasoning_control.report import paired_effect


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_fixture_suite_is_marked_as_harness_only(self):
        result = run_experiment(suite(), FixtureModel(), Config(), self.root / 'run')
        self.assertTrue(result['complete'])
        self.assertEqual(result['episodes_recorded'], 48)
        self.assertFalse(result['hypothesis_tested'])
        self.assertEqual(result['paired_vs_baseline'], {})
        self.assertEqual(result['arms']['combined']['success_rate'], 1)
        self.assertFalse((self.root / 'run.partial').exists())
        with self.assertRaises(FileExistsError):
            run_experiment(suite(), FixtureModel(), Config(), self.root / 'run')

    def test_two_agents_share_call_budget(self):
        row = run_episode(suite()[0], 'combined', 0, FixtureModel(),
                          Config(max_calls=5, agents=2), self.root / 'episode')
        self.assertEqual(row['calls'], 5)
        self.assertEqual(row['metrics']['status'], 'call_budget_exhausted')
        calls = [json.loads(x) for x in (self.root / 'episode/model_calls.jsonl').read_text().splitlines()]
        self.assertEqual([c['actor'] for c in calls], [0, 1, 0, 1, 0])

    def test_guard_does_not_change_model_prompt(self):
        self.assertEqual(prompt('baseline'), prompt('guard'))
        self.assertEqual(prompt('reflect'), prompt('combined'))
        self.assertNotEqual(prompt('baseline'), prompt('reflect'))

    def test_hidden_goal_and_fault_are_absent_from_prompts(self):
        run_episode(suite()[8], 'combined', 0, FixtureModel(),
                    Config(max_calls=1), self.root / 'episode')
        call = json.loads((self.root / 'episode/model_calls.jsonl').read_text().splitlines()[0])
        text = json.dumps(call['messages'])
        for private in ('ambiguous_exact', 'required_questions', 'expected_abstain', 'scene_seed'):
            self.assertNotIn(private, text)

    def test_budget_exhaustion_before_provider_call(self):
        model = FixtureModel()
        with patch.object(model, 'complete', side_effect=AssertionError('must not call')):
            row = run_episode(suite()[0], 'baseline', 0, model,
                              Config(max_tokens=1), self.root / 'episode')
        self.assertEqual(row['calls'], 0)
        self.assertEqual(row['metrics']['status'], 'budget_exhausted')

    def test_provider_overrun_is_excluded(self):
        model = FixtureModel()
        with patch.object(model, 'complete', return_value=Response('{}', 5, 100000)):
            row = run_episode(suite()[0], 'baseline', 0, model, Config(), self.root / 'episode')
        self.assertIn('exceeded', row['infrastructure_error'])
        self.assertFalse(row['usage_complete'])

    def test_provider_failure_stops_further_paid_calls(self):
        model = FixtureModel()
        with patch.object(model, 'complete', side_effect=ProviderError('HTTP 401')) as complete:
            result = run_experiment(suite(), model, Config(), self.root / 'run')
        self.assertEqual(complete.call_count, 1)
        self.assertFalse(result['complete'])
        self.assertEqual(result['infrastructure_errors'], 1)

    def test_invalid_json_consumes_budget(self):
        model = FixtureModel()
        with patch.object(model, 'complete', return_value=Response('invalid', 10, 2)):
            row = run_episode(suite()[0], 'baseline', 0, model,
                              Config(max_calls=3), self.root / 'episode')
        self.assertEqual(row['calls'], 3)
        self.assertEqual(row['tokens'], 36)
        self.assertFalse(row['metrics']['success'])

    def test_unexpected_crash_preserves_partial_run(self):
        model = FixtureModel()
        with patch.object(model, 'complete', side_effect=RuntimeError('interrupted')):
            with self.assertRaises(RuntimeError):
                run_experiment(suite(), model, Config(), self.root / 'run')
        self.assertFalse((self.root / 'run').exists())
        self.assertTrue((self.root / 'run.partial/metadata.json').exists())
        with self.assertRaises(FileExistsError):
            run_experiment(suite(), model, Config(), self.root / 'run')

    def test_paired_report_excludes_both_sides_of_infrastructure_failure(self):
        def row(case, arm, success, error=None):
            return {'case_id': case, 'seed': 0, 'arm': arm, 'infrastructure_error': error,
                    'agents': 1, 'metrics': {'success': success}}
        rows = [row('a', 'baseline', False), row('a', 'combined', True),
                row('b', 'baseline', False), row('b', 'combined', False, 'error')]
        result = paired_effect(rows, 'combined', draws=100)
        self.assertEqual(result['difference'], 1)
        self.assertEqual(result['excluded_pairs'], 1)
        with self.assertRaises(ValueError):
            paired_effect(rows + rows[:1], 'combined')


class APITests(unittest.TestCase):
    def test_credentials_are_not_metadata(self):
        model = ChatCompletionsModel('test', 'https://example.com/v1', 'secret')
        self.assertNotIn('secret', json.dumps(model.settings))

    def test_plain_http_allowed_only_on_loopback(self):
        ChatCompletionsModel('test', 'http://127.0.0.1:1234/v1')
        with self.assertRaises(ValueError):
            ChatCompletionsModel('test', 'http://example.com/v1', 'secret')
        with self.assertRaises(ValueError):
            ChatCompletionsModel('test', 'https://user:secret@example.com/v1')

    def test_request_budget_and_reported_usage(self):
        model = ChatCompletionsModel('test', 'https://example.com/v1', 'secret')
        class Reply:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return json.dumps({
                'choices': [{'message': {'content': '{"tool":"finish","args":{}}'}}],
                'usage': {'prompt_tokens': 42, 'completion_tokens': 18}}).encode()
        with patch('urllib.request.urlopen', return_value=Reply()) as opened:
            response = model.complete([{'role': 'user', 'content': 'test'}], 100)
        payload = json.loads(opened.call_args.args[0].data)
        self.assertEqual(payload['max_completion_tokens'], 100)
        self.assertEqual(payload['model'], 'test')
        self.assertEqual((response.input_tokens, response.output_tokens), (42, 18))

    def test_missing_usage_fails_closed(self):
        model = ChatCompletionsModel('test', 'https://example.com/v1')
        class Reply:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{"choices": [{"message": {"content": "{}"}}]}'
        with patch('urllib.request.urlopen', return_value=Reply()):
            with self.assertRaises(ProviderError):
                model.complete([], 100)

    def test_malformed_message_is_an_infrastructure_error(self):
        model = ChatCompletionsModel('test', 'https://example.com/v1')
        class Reply:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{"choices":[{"message":null}],"usage":{"prompt_tokens":1,"completion_tokens":1}}'
        with patch('urllib.request.urlopen', return_value=Reply()):
            with self.assertRaises(ProviderError):
                model.complete([], 100)


if __name__ == '__main__':
    unittest.main()
