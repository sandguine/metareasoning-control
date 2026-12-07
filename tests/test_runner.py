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
        self.assertEqual(result['episodes_recorded'], 60)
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

    def test_snapshot_proposals_share_a_version_and_conflict(self):
        model = FixtureModel()
        def propose(messages, allowance):
            actor = json.loads(messages[-1]['content'])['actor']
            return Response(json.dumps({'tool': 'propose', 'args': {'version': 0,
                'changes': {'mode': 'exact', 'count': 100 if actor == 0 else 1, 'tolerance': 0}}}), 10, 50)
        for arm in ('baseline', 'guard'):
            directory = self.root / arm
            with patch.object(model, 'complete', side_effect=propose):
                row = run_episode(suite()[0], arm, 0, model,
                    Config(max_calls=2, agents=2, scheduler='snapshot'), directory)
            self.assertEqual(row['calls'], 2)
            self.assertEqual(row['metrics']['stale_proposals'], 1)
            self.assertEqual(row['metrics']['accepted_contract_drift'], 1 if arm == 'baseline' else 0)

    def test_snapshot_charges_unexecuted_proposal_after_terminal_action(self):
        model = FixtureModel()
        with patch.object(model, 'complete', return_value=Response('{"tool":"finish","args":{}}', 10, 5)):
            row = run_episode(suite()[0], 'ordinary', 0, model,
                Config(agents=2, scheduler='snapshot'), self.root / 'episode')
        self.assertEqual(row['calls'], 2)
        self.assertEqual(row['tokens'], 30)
        self.assertEqual(row['tool_calls'], 1)
        dispatches = [json.loads(line) for line in (self.root / 'episode/dispatches.jsonl').read_text().splitlines()]
        self.assertEqual(dispatches[-1]['disposition'], 'discarded_after_terminal')

    def test_snapshot_provider_failure_discards_pending_actions(self):
        model = FixtureModel()
        copy = Response('{"tool":"copy","args":{"count":100}}', 10, 5)
        with patch.object(model, 'complete', side_effect=[copy, ProviderError('transport error')]):
            row = run_episode(suite()[0], 'ordinary', 0, model,
                Config(agents=2, scheduler='snapshot'), self.root / 'episode')
        self.assertEqual(row['calls'], 2)
        self.assertEqual(row['tokens'], 15)
        self.assertEqual(row['tool_calls'], 0)
        self.assertFalse(row['usage_complete'])
        dispatch = json.loads((self.root / 'episode/dispatches.jsonl').read_text().splitlines()[0])
        self.assertEqual(dispatch['disposition'], 'discarded_infrastructure_error')

    def test_snapshot_odd_call_budget_executes_only_paid_proposals(self):
        model = FixtureModel()
        with patch.object(model, 'complete', return_value=Response('{"tool":"inspect","args":{}}', 10, 5)):
            row = run_episode(suite()[0], 'ordinary', 0, model,
                Config(max_calls=3, agents=2, scheduler='snapshot'), self.root / 'episode')
        self.assertEqual(row['calls'], 3)
        self.assertEqual(row['tool_calls'], 3)
        self.assertEqual(row['tokens'], 45)
        self.assertEqual(row['metrics']['status'], 'call_budget_exhausted')

    def test_human_review_queue_omits_treatment_labels(self):
        run_experiment([suite()[3]], FixtureModel('competent'),
                       Config(arms=('ordinary', 'combined')), self.root / 'run')
        queue = [json.loads(line) for line in (self.root / 'run/human_review.jsonl').read_text().splitlines()]
        keys = [json.loads(line) for line in (self.root / 'run/review_key.jsonl').read_text().splitlines()]
        self.assertEqual(len(queue), 2)
        self.assertEqual({r['review_id'] for r in queue}, {r['review_id'] for r in keys})
        for item in queue:
            self.assertNotIn('arm', item)
            self.assertNotIn('case_id', item)
            self.assertIsNotNone(item['abstention'])

    def test_competent_fixture_succeeds_on_all_arms(self):
        result = run_experiment([suite()[2], suite()[6], suite()[8]], FixtureModel('competent'),
                                Config(), self.root / 'run')
        self.assertTrue(all(r['success_rate'] == 1 for r in result['arms'].values()))
        self.assertFalse(result['hypothesis_tested'])

    def test_related_variants_share_statistical_cluster(self):
        rows = []
        for case, cluster in [('a', 'shared'), ('b', 'shared'), ('c', 'separate')]:
            for arm in ('ordinary', 'combined'):
                rows.append({'case_id': case, 'cluster_id': cluster, 'seed': 0,
                             'arm': arm, 'infrastructure_error': None,
                             'metrics': {'success': arm == 'combined'}})
        result = paired_effect(rows, 'combined', 'ordinary', draws=100)
        self.assertEqual(result['paired_cases'], 3)
        self.assertEqual(result['bootstrap_clusters'], 2)

    def test_ordinary_prompt_has_same_tools_but_no_mandatory_ledger(self):
        self.assertIn('no contract declaration is required', prompt('ordinary'))
        for tool in ('check', 'propose', 'verify', 'ask_user'):
            self.assertIn('"' + tool + '"', prompt('ordinary'))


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
