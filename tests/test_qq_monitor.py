import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

spec = importlib.util.spec_from_file_location('qq_monitor', Path(__file__).resolve().parents[1] / 'deploy/pighub/qq_monitor.py')
monitor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)


class MonitorTests(unittest.TestCase):
    def test_event_only_includes_diagnostic_metadata(self):
        result = monitor.docker_event({'Action': 'die', 'timeNano': 42, 'Actor': {
            'ID': 'container-id', 'Attributes': {'exitCode': '0', 'token': 'secret', 'message': 'private'}}})
        self.assertEqual(result['action'], 'die')
        self.assertEqual(result['exit_code'], '0')
        self.assertNotIn('secret', str(result))
        self.assertNotIn('private', str(result))

    def test_snapshot_preserves_exit_and_restart_evidence(self):
        completed = Mock(stdout=json.dumps([{'Id': 'abc', 'RestartCount': 2, 'State': {
            'Status': 'running', 'StartedAt': 'start', 'FinishedAt': 'finish',
            'ExitCode': 0, 'OOMKilled': False, 'Pid': 123}}]))
        with patch.object(monitor.subprocess, 'run', return_value=completed):
            result = monitor.snapshot()
        self.assertEqual(result['restart_count'], 2)
        self.assertEqual(result['finished'], 'finish')
