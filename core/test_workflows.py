from django.test import TestCase, override_settings
from .management.commands.check_workflows import run_checks


@override_settings(PUBLIC_ORIGIN="https://testserver")
class WorkflowTest(TestCase):
    def test_workflows(self):
        self.assertIn("PASS", run_checks())
