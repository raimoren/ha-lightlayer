import unittest
from tools.testlayer_gate import verify


class Gate(unittest.TestCase):
    def run_case(self, missing=False, result="success", stale=False):
        sha = "a"*40
        title = None

        def fake(path, body=None):
            nonlocal title
            if body:
                self.assertEqual(body["ref"], "develop")
                self.assertEqual(body["inputs"]["candidate"], sha)
                self.assertNotIn("confirm", body["inputs"])
                title = "Acceptance " + sha + " " + body["inputs"]["request_id"]
                return {}
            run = dict(id=45, event="workflow_dispatch", head_branch="develop",
                       path=".github/workflows/check.yml", display_title="old" if stale else title)
            if "branch=" in path:
                return dict(workflow_runs=[dict(run, status="queued")])
            if path == "/runs/45":
                return dict(run, status="completed", conclusion=result)
            self.assertEqual(path, "/runs/45/jobs?per_page=100")
            names = ["checks", "acceptance (stable)", "acceptance (dev)"]
            return dict(jobs=[dict(name=n, conclusion="success") for n in names[:2 if missing else 3]])

        return verify(sha, fake, lambda _: None, 2)

    def test_require_complete_fresh_run(self):
        self.assertTrue(self.run_case())
        self.assertFalse(self.run_case(missing=True))
        self.assertFalse(self.run_case(stale=True))
        for result in ("cancelled", "failure", "skipped"):
            self.assertFalse(self.run_case(result=result))
        self.assertFalse(verify("master", lambda *_: self.fail()))

    def test_release_requires_fresh_acceptance(self):
        from pathlib import Path
        import yaml
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        jobs = yaml.safe_load((root / "release.yml").read_text())["jobs"]
        self.assertEqual(jobs["acceptance"]["uses"], "./.github/workflows/testlayer.yml")
        self.assertEqual(jobs["release"]["needs"], "acceptance")
        self.assertIn("success()", jobs["release"]["if"])
        self.assertIn("inputs.confirm != 'VERIFY ONLY'", jobs["release"]["if"])
        self.assertEqual([name for name, job in jobs.items()
                          if job.get("permissions", {}).get("contents") == "write"], ["release"])

    def test_credentials_required(self):
        from unittest.mock import patch
        with patch.dict("os.environ", {}, clear=True), self.assertRaises(RuntimeError):
            verify("a"*40)
