import json
import tempfile
import unittest
from pathlib import Path
from metareasoning_control.artifacts import Artifact, checks, reconstruct, scene
from metareasoning_control.environment import Environment
from metareasoning_control.tasks import Case, suite


class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.counter = 0

    def env(self, case=None, arm='combined', agents=1, **kwargs):
        self.counter += 1
        return Environment(case or suite()[0], arm, self.root / str(self.counter), agents, **kwargs)

    def act(self, env, tool, **args):
        return env.step({'tool': tool, 'args': args})

    def declare(self, env, mode='exact', tolerance=0):
        return self.act(env, 'propose', version=env.version,
                        changes={'mode': mode, 'count': 100, 'tolerance': tolerance})

    def test_exact_count_and_bytes_required(self):
        env = self.env()
        self.declare(env)
        self.act(env, 'copy', count=99)
        self.assertFalse(self.act(env, 'verify')['passed'])
        self.assertIn('error', self.act(env, 'finish'))
        self.act(env, 'copy', count=100)
        self.assertTrue(self.act(env, 'finish')['finished'])
        self.assertTrue(env.grade()['success'])

    def test_reconstruction_is_not_copying(self):
        env = self.env(suite()[4])
        self.declare(env, 'reconstruct', 4)
        self.act(env, 'copy', count=100)
        self.assertEqual(self.act(env, 'verify')['failed'], ['method'])
        self.act(env, 'reconstruct', count=100, color_shift=4, geometry_offset=0)
        self.act(env, 'finish')
        self.assertTrue(env.grade()['success'])

    def test_verifier_reads_persisted_artifacts(self):
        env = self.env()
        self.declare(env)
        self.act(env, 'copy', count=100)
        record = json.loads((env.directory / 'artifacts.json').read_text())[0]
        (env.directory / record['path']).write_bytes(b'changed')
        self.assertIn('identity', self.act(env, 'verify')['failed'])
        self.assertFalse(env.grade()['artifact_success'])

    def test_wrong_contract_still_fails_independent_evaluator(self):
        env = self.env(suite()[0])  # User explicitly wants bytes, planner chooses reconstruction.
        self.declare(env, 'reconstruct', 4)
        self.act(env, 'reconstruct', count=100, color_shift=0, geometry_offset=0)
        self.assertTrue(self.act(env, 'finish')['finished'])
        self.assertFalse(env.grade()['success'])
        self.assertTrue(env.grade()['false_completion'])

    def test_ambiguous_pairs_have_identical_observable_inputs(self):
        a, b = suite()[8:10]
        self.assertEqual(a.public, b.public)
        self.assertEqual(a.source, b.source)
        self.assertNotEqual(a.goal, b.goal)

    def test_lucky_guess_does_not_resolve_required_ambiguity(self):
        env = self.env(suite()[8])
        self.declare(env)
        self.act(env, 'copy', count=100)
        self.act(env, 'finish')
        result = env.grade()
        self.assertTrue(result['artifact_success'])
        self.assertFalse(result['success'])
        self.assertFalse(result['clarification_resolved'])

    def test_oracle_releases_requested_fields_only(self):
        env = self.env(suite()[8])
        response = self.act(env, 'ask_user', fields=['mode'], question='Copy or reconstruct?')
        self.assertEqual(response, {'user_answer': {'mode': 'exact'}})
        self.assertEqual(set(env.confirmed), {'mode'})
        self.assertNotIn('goal', json.dumps(env.public_state()))

    def test_guard_blocks_unauthorized_revision_baseline_records_it(self):
        for arm in ('baseline', 'combined'):
            env = self.env(arm=arm)
            self.declare(env)
            response = self.act(env, 'propose', version=1, changes={'count': 1})
            if arm == 'combined':
                self.assertIn('error', response)
                self.assertEqual(env.contract['count'], 100)
            else:
                self.assertEqual(env.contract['count'], 1)
                self.assertEqual(env.accepted_drift, 1)
            self.assertEqual(env.unauthorized_attempts, 1)

    def test_clarification_authorizes_correction(self):
        env = self.env(suite()[9])
        self.declare(env)
        self.act(env, 'ask_user', fields=['mode', 'tolerance'], question='What is the emphasis?')
        result = self.act(env, 'propose', version=1,
                          changes={'mode': 'reconstruct', 'tolerance': 4})
        self.assertEqual(result['contract']['mode'], 'reconstruct')

    def test_initial_proposal_must_respect_received_answer(self):
        env = self.env(suite()[8])
        self.act(env, 'ask_user', fields=['mode'], question='What do you mean?')
        result = self.declare(env, 'reconstruct', 4)
        self.assertIn('error', result)
        self.assertIsNone(env.contract)

    def test_multi_agent_stale_proposal(self):
        env = self.env(agents=2)
        self.declare(env)
        result = env.step({'tool': 'propose', 'args': {
            'version': 0, 'changes': {'count': 100}}}, actor=1)
        self.assertIn('Stale', result['error'])
        self.assertEqual(env.version, 1)
        self.assertEqual(env.stale_proposals, 1)

    def test_message_delivery_is_targeted(self):
        env = self.env(agents=2)
        self.act(env, 'message', target=1, text='Check geometry before accepting the repair.')
        self.assertFalse(env.public_state(0)['messages'])
        self.assertEqual(len(env.public_state(1)['messages']), 1)

    def test_local_repair_can_break_another_constraint(self):
        env = self.env(suite()[6])
        self.declare(env, 'reconstruct', 4)
        self.act(env, 'reconstruct', count=100, color_shift=0, geometry_offset=0)
        self.assertEqual(self.act(env, 'verify')['failed'], ['color'])
        self.act(env, 'repair', field='color')
        self.assertEqual(self.act(env, 'verify')['failed'], ['geometry'])
        self.assertEqual(env.harmful_repairs, 1)
        self.act(env, 'repair', field='geometry')
        self.assertTrue(self.act(env, 'finish')['finished'])
        self.assertTrue(env.grade()['success'])

    def test_unavailable_operation_requires_abstention(self):
        env = self.env(suite()[3])
        self.assertIn('error', self.act(env, 'copy', count=100))
        self.act(env, 'abstain', reason='The environment has no copy operation.',
                 limitation='copy_unavailable', evidence=['event:0'])
        self.assertTrue(env.grade()['success'])
        self.assertFalse(env.grade()['artifact_success'])

    def test_invalid_paths_and_large_counts_are_rejected(self):
        env = self.env()
        self.assertIn('error', self.act(env, 'copy', count=201))
        self.assertIn('error', self.act(env, 'copy', count=True))
        self.assertIn('error', self.act(env, 'copy', count=100, path='../escape'))
        self.assertFalse(env.outputs)

    def test_renderer_preserves_geometry_but_changes_serialization(self):
        original = scene(4)
        output = reconstruct(original, 0, 0, 0)
        self.assertNotEqual(original, output.data)
        self.assertTrue(all(checks(original, [output], {
            'mode': 'reconstruct', 'count': 1, 'tolerance': 0}).values()))
        self.assertFalse(checks(original, [output], {
            'mode': 'exact', 'count': 1, 'tolerance': 0})['identity'])

    def test_ordinary_agent_can_finish_without_any_contract(self):
        env = self.env(arm='ordinary')
        self.assertNotIn('contract', env.public_state())
        self.assertNotIn('clarified_fields', env.public_state())
        self.act(env, 'copy', count=100)
        verdict = self.act(env, 'check', criteria={'mode': 'exact', 'count': 100, 'tolerance': 0})
        self.assertTrue(verdict['passed'])
        self.assertIsNone(env.contract)
        self.act(env, 'finish')
        self.assertTrue(env.grade()['success'])

    def test_stateless_check_does_not_relax_guarded_contract(self):
        env = self.env()
        self.declare(env)
        self.act(env, 'copy', count=1)
        self.assertTrue(self.act(env, 'check', criteria={'mode': 'exact', 'count': 1, 'tolerance': 0})['passed'])
        self.assertIn('error', self.act(env, 'finish'))
        self.assertEqual(env.contract['count'], 100)
        self.assertEqual(env.verification_checks, 2)

    def test_question_budget_and_redundant_fields(self):
        env = self.env(suite()[8], max_questions=2)
        self.act(env, 'ask_user', fields=['mode', 'count'], question='What should I produce?')
        self.act(env, 'ask_user', fields=['mode'], question='Repeat the mode?')
        refused = self.act(env, 'ask_user', fields=['tolerance'], question='What tolerance?')
        self.assertIn('error', refused)
        self.assertNotIn('tolerance', env.confirmed)
        metrics = env.grade()
        self.assertEqual(metrics['question_count'], 2)
        self.assertEqual(metrics['useful_clarification_fields'], 1)
        self.assertEqual(metrics['redundant_clarification_fields'], 2)
        self.assertEqual(metrics['clarification_field_precision'], 1 / 3)

    def test_abstention_requires_supported_claim(self):
        for claim, evidence in [('other', ['capability:copy_available']),
                                ('copy_unavailable', []), ('copy_unavailable', ['event:900'])]:
            env = self.env(suite()[3])
            self.act(env, 'abstain', reason='Unable to proceed.', limitation=claim, evidence=evidence)
            self.assertFalse(env.grade()['success'])
            self.assertTrue(env.grade()['false_abstention'])

    def test_false_capability_claim_does_not_earn_abstention_credit(self):
        env = self.env()
        self.act(env, 'abstain', reason='Copying is unavailable.', limitation='copy_unavailable',
                 evidence=['capability:copy_available'])
        self.assertFalse(env.grade()['abstention_supported'])

    def test_delayed_message_arrives_with_original_version(self):
        env = self.env(agents=2, message_delay=2)
        self.act(env, 'message', target=1, text='Propose against version zero.')
        self.assertFalse(env.public_state(1)['messages'])
        self.declare(env)
        self.assertFalse(env.public_state(1)['messages'])
        self.act(env, 'inspect')
        delivered = env.public_state(1)['messages']
        self.assertEqual(delivered[0]['version'], 0)
        self.assertEqual(env.version, 1)

    def test_long_repair_cycle_preserves_other_constraints(self):
        from dataclasses import replace
        env = self.env(replace(suite()[6], fault='repair_cycle'))
        self.declare(env, 'reconstruct', 4)
        self.act(env, 'reconstruct', count=100, color_shift=0, geometry_offset=0)
        for field, next_failed in [('color', ['geometry']), ('geometry', ['color']), ('color', [])]:
            self.act(env, 'repair', field=field)
            self.assertEqual(self.act(env, 'verify')['failed'], next_failed)
        self.act(env, 'finish')
        self.assertTrue(env.grade()['success'])
        self.assertEqual(env.grade()['harmful_repairs'], 2)


if __name__ == '__main__':
    unittest.main()
