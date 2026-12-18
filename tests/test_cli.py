"""Teste de CLI ponta a ponta (projeto -> asset -> timeline -> render -> QA -> aprovação -> publicação)."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.media import make_media

REPO_ROOT = Path(__file__).resolve().parents[1]


def cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "avp", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )


class CLITests(unittest.TestCase):
    def test_full_flow_and_publish_gate(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        media = make_media(base / "raw.mp4", seconds=3, width=320, height=240)

        created = cli(
            "project", "create",
            "--base", str(base),
            "--client", "CLI Teste",
            "--name", "Fluxo CLI",
            "--type", "commercial_video",
            "--project-id", "PRJ-CLI-1",
        )
        self.assertEqual(created.returncode, 0, created.stderr)
        project_dir = json.loads(created.stdout)["project_dir"]

        asset = cli("project", "asset", "--project", project_dir, "--source", str(media), "--category", "video")
        self.assertEqual(asset.returncode, 0, asset.stderr)
        self.assertEqual(json.loads(asset.stdout)["id"], "AST-0001")

        init = cli("timeline", "init", "--project", project_dir, "--profile", "320x240", "--fps", "25")
        self.assertEqual(init.returncode, 0, init.stderr)

        clips = [
            ("v1", "S1", 0, 1.5),
            ("v1", "S2", 1.5, 1.5),
            ("a1", "S1", 0, 3),
        ]
        for track, scene, start, duration in clips:
            added = cli(
                "timeline", "add",
                "--project", project_dir,
                "--track", track,
                "--asset", "AST-0001",
                "--scene", scene,
                "--start", str(start),
                "--duration", str(duration),
            )
            self.assertEqual(added.returncode, 0, added.stderr)

        rendered = cli("render", "--project", project_dir, "--preset", "preview")
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        render = json.loads(rendered.stdout)
        self.assertTrue(Path(render["output"]).is_file())

        qa = cli("qa", "--project", project_dir)
        self.assertEqual(qa.returncode, 0, qa.stderr)
        self.assertEqual(json.loads(qa.stdout)["status"], "success")

        sha = hashlib.sha256(Path(render["output"]).read_bytes()).hexdigest()
        approved = cli(
            "approve", "--project", project_dir,
            "--gate", "publication",
            "--artifact", sha,
            "--reviewer", "Fabiano",
            "--platform", "youtube",
            "--account", "canal-cli",
        )
        self.assertEqual(approved.returncode, 0, approved.stderr)
        approval_id = json.loads(approved.stdout)["approval_id"]

        dry = cli(
            "publish", "--project", project_dir,
            "--platform", "youtube",
            "--account", "canal-cli",
            "--approval-id", approval_id,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertEqual(json.loads(dry.stdout)["status"], "dry_run")

        blocked = cli(
            "publish", "--project", project_dir,
            "--platform", "youtube",
            "--account", "outro",
            "--approval-id", approval_id,
        )
        self.assertEqual(blocked.returncode, 1)
        self.assertIn("bloqueada", blocked.stderr.lower())

        analyzed = cli("analyze", "--input", str(media))
        self.assertEqual(analyzed.returncode, 0, analyzed.stderr)
        analysis = json.loads(analyzed.stdout)
        self.assertIsNotNone(analysis["inspect"]["duration"])
        self.assertGreaterEqual(len(analysis["index"]["segments"]), 1)



def _prepare_project(base: Path, project_id: str, media: Path, profile: str = "320x240"):
    created = cli(
        "project", "create",
        "--base", str(base),
        "--client", "CLI Teste",
        "--name", f"Fluxo {project_id}",
        "--type", "commercial_video",
        "--project-id", project_id,
    )
    assert created.returncode == 0, created.stderr
    project_dir = json.loads(created.stdout)["project_dir"]

    asset = cli("project", "asset", "--project", project_dir, "--source", str(media), "--category", "video")
    assert asset.returncode == 0, asset.stderr

    init = cli("timeline", "init", "--project", project_dir, "--profile", profile, "--fps", "25")
    assert init.returncode == 0, init.stderr

    for track, scene, start, duration in (
        ("v1", "S1", 0, 1.5),
        ("v1", "S2", 1.5, 1.5),
        ("a1", "S1", 0, 3),
    ):
        added = cli(
            "timeline", "add",
            "--project", project_dir,
            "--track", track,
            "--asset", "AST-0001",
            "--scene", scene,
            "--start", str(start),
            "--duration", str(duration),
        )
        assert added.returncode == 0, added.stderr

    rendered = cli("render", "--project", project_dir, "--preset", "preview")
    assert rendered.returncode == 0, rendered.stderr
    render = json.loads(rendered.stdout)
    sha = hashlib.sha256(Path(render["output"]).read_bytes()).hexdigest()
    return project_dir, render, sha


class CLIQAGateTests(unittest.TestCase):
    def test_publication_blocked_without_qa(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        media = make_media(base / "raw.mp4", seconds=3, width=320, height=240)
        project_dir, _, sha = _prepare_project(base, "PRJ-CLI-QA1", media)

        approved = cli(
            "approve", "--project", project_dir,
            "--gate", "publication",
            "--artifact", sha,
            "--reviewer", "Fabiano",
            "--platform", "youtube",
            "--account", "canal-qa",
        )
        self.assertEqual(approved.returncode, 0, approved.stderr)
        approval_id = json.loads(approved.stdout)["approval_id"]

        blocked = cli(
            "publish", "--project", project_dir,
            "--platform", "youtube",
            "--account", "canal-qa",
            "--approval-id", approval_id,
        )
        self.assertEqual(blocked.returncode, 1)
        self.assertIn("qa registrado", blocked.stderr.lower())

        qa = cli("qa", "--project", project_dir)
        self.assertEqual(qa.returncode, 0, qa.stderr)
        self.assertEqual(json.loads(qa.stdout)["status"], "success")

        ok = cli(
            "publish", "--project", project_dir,
            "--platform", "youtube",
            "--account", "canal-qa",
            "--approval-id", approval_id,
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(json.loads(ok.stdout)["status"], "dry_run")

    def test_publication_blocked_when_qa_needs_review(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        media = make_media(base / "black.mp4", seconds=3, width=320, height=240, color="black")
        project_dir, _, sha = _prepare_project(base, "PRJ-CLI-QA2", media)

        qa = cli("qa", "--project", project_dir)
        self.assertEqual(qa.returncode, 2, qa.stderr)
        self.assertEqual(json.loads(qa.stdout)["status"], "needs_review")

        approved = cli(
            "approve", "--project", project_dir,
            "--gate", "publication",
            "--artifact", sha,
            "--reviewer", "Fabiano",
            "--platform", "youtube",
            "--account", "canal-qa2",
        )
        self.assertEqual(approved.returncode, 0, approved.stderr)
        approval_id = json.loads(approved.stdout)["approval_id"]

        blocked = cli(
            "publish", "--project", project_dir,
            "--platform", "youtube",
            "--account", "canal-qa2",
            "--approval-id", approval_id,
        )
        self.assertEqual(blocked.returncode, 1)
        self.assertIn("needs_review", blocked.stderr.lower())


if __name__ == "__main__":
    unittest.main()