import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class CLITests(unittest.TestCase):
    def test_manifest_audit_and_plan_work_without_model_access(self):
        with tempfile.TemporaryDirectory() as temp:
            def command(*args):
                return subprocess.run([sys.executable, '-m', 'metareasoning_control', *map(str, args)],
                                      capture_output=True, text=True, check=True)
            dev, test = Path(temp) / 'dev.json', Path(temp) / 'test.json'
            command('generate', '--split', 'development', '--variants', 1, '--out', dev)
            command('generate', '--split', 'test', '--variants', 1, '--out', test)
            self.assertTrue(json.loads(command('audit', '--manifest', dev, '--against', test).stdout)['passed'])
            plan = json.loads(command('plan', '--manifest', test, '--agents', 2, '--scheduler', 'snapshot').stdout)
            self.assertEqual(plan['network_calls'], 0)
            self.assertEqual(plan['episodes'], 60)
            self.assertEqual(plan['maximum_answered_questions'], 180)
            leaked = subprocess.run([sys.executable, '-m', 'metareasoning_control', 'audit',
                                     '--manifest', str(dev), '--against', str(dev)], capture_output=True)
            self.assertEqual(leaked.returncode, 1)


if __name__ == '__main__':
    unittest.main()
