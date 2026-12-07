import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from metareasoning_control.datasets import audit, fingerprint, freeze, generate, load_manifest
from metareasoning_control.models import FixtureModel
from metareasoning_control.runner import Config, run_episode


class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_manifests_are_reproducible_immutable_and_tamper_checked(self):
        cases = generate('validation', variants=1, seed=17)
        path = self.root / 'validation.json'
        freeze(cases, path)
        self.assertEqual(fingerprint(load_manifest(path)), fingerprint(cases))
        self.assertEqual(fingerprint(generate('validation', 1, 17)), fingerprint(cases))
        with self.assertRaises(FileExistsError):
            freeze(cases, path)
        data = json.loads(path.read_text())
        data['cases'][0]['count'] += 1
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            load_manifest(path)

    def test_generated_splits_have_no_exact_overlap(self):
        sets = [generate(split, 2, 17) for split in ('development', 'validation', 'test')]
        for a, b in ((0, 1), (0, 2), (1, 2)):
            self.assertTrue(audit(sets[a], sets[b])['passed'])

    def test_relabeling_cannot_hide_request_and_source_leakage(self):
        left = generate('development', 1, 17)
        disguised = [replace(left[0], id='new-id', split='test', template_id='new-template', cluster_id='new-cluster')]
        result = audit(left, disguised)
        self.assertFalse(result['passed'])
        self.assertTrue(result['overlap']['requests'])
        self.assertTrue(result['overlap']['source_hashes'])

    def test_counterfactual_intents_share_observable_inputs(self):
        cases = [c for c in generate('validation', 1, 17) if c.family == 'mode']
        self.assertEqual(len(cases), 2)
        self.assertEqual(cases[0].public, cases[1].public)
        self.assertEqual(cases[0].source, cases[1].source)
        self.assertNotEqual(cases[0].goal, cases[1].goal)
        self.assertEqual(cases[0].cluster_id, cases[1].cluster_id)

    def test_manifest_hidden_metadata_never_enters_model_messages(self):
        case = generate('validation', 1, 17)[0]
        run_episode(case, 'ordinary', 0, FixtureModel(), Config(max_calls=1), self.root / 'episode')
        call = json.loads((self.root / 'episode/model_calls.jsonl').read_text().splitlines()[0])
        message = json.dumps(call['messages'])
        for hidden in ('template_id', 'cluster_id', 'scene_seed', 'required_questions', case.id):
            self.assertNotIn(hidden, message)

    def test_manifest_rejects_mixed_splits(self):
        with self.assertRaises(ValueError):
            freeze([generate('development', 1)[0], generate('test', 1)[0]], self.root / 'mixed.json')


if __name__ == '__main__':
    unittest.main()
