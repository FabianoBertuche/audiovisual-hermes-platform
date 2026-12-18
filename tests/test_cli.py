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


if __name__ == "__main__":
    unittest.main()