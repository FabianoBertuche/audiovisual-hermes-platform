"""Teste ponta a ponta: briefing -> projeto -> timeline -> render -> QA -> aprovação -> dry-run.

Verifica também que originais não são sobrescritos e que publicação exige
a aprovação exata do artefato/conta.
"""

import hashlib
import tempfile
import unittest
from pathlib import Path

from avp.errors import PublishingBlocked
from avp.project import Project
from avp.publishing import PublishingAdapter
from tests.media import make_media


class EndToEndTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.media = make_media(self.root / "raw.mp4", seconds=4)
        self.source_hash = hashlib.sha256(self.media.read_bytes()).hexdigest()

        self.project = Project.create(
            self.root,
            "Cliente Teste",
            "Campanha Teste",
            "commercial_video",
            objective="Apresentar produto em 4s",
            project_id="PRJ-0001",
        )
        self.asset = self.project.add_asset(self.media, "video")
        self.video_asset = self.asset["id"]

        timeline = {
            "project_id": "PRJ-0001",
            "profile": {"width": 320, "height": 240, "fps": 25, "audio_sample_rate": 48000},
            "tracks": [
                {
                    "id": "v1",
                    "type": "video",
                    "clips": [
                        {"scene_id": "S1", "asset": self.video_asset, "start": 0, "duration": 2},
                        {"scene_id": "S2", "asset": self.video_asset, "start": 2, "duration": 2},
                    ],
                },
                {
                    "id": "a1",
                    "type": "audio",
                    "clips": [
                        {"scene_id": "S1", "asset": self.video_asset, "start": 0, "duration": 2},
                        {"scene_id": "S2", "asset": self.video_asset, "start": 2, "duration": 2},
                    ],
                },
            ],
        }
        self.timeline = self.project.save_timeline(timeline)
        self.render = self.project.render(preset="final")
        self.report = self.project.qa()

    def test_render_and_qa_succeed(self):
        self.assertTrue(Path(self.render["output"]).is_file())
        self.assertEqual(self.report["status"], "success", self.report["failed_checks"] + self.report["warnings"])
        self.assertEqual(self.report["profile"]["width"], 320)
        self.assertEqual(self.report["profile"]["height"], 240)

    def test_versions_are_recorded(self):
        kinds = {item["kind"] for item in self.project.manifest.get("version_records", [])}
        self.assertIn("timeline", kinds)
        self.assertIn("render", kinds)
        timelines = self.project.list_timelines()
        self.assertEqual(len(timelines), 1)
        self.assertEqual(timelines[0]["version"], 1)

    def test_originals_are_never_overwritten(self):
        self.assertEqual(hashlib.sha256(self.media.read_bytes()).hexdigest(), self.source_hash)
        stored = Path(self.asset["file_path"])
        self.assertTrue(stored.is_file())
        self.assertEqual(hashlib.sha256(stored.read_bytes()).hexdigest(), self.source_hash)
        self.assertNotEqual(stored, self.media)

    def test_publication_flow_requires_exact_approval(self):
        sha = self.render["sha256"]
        approval = self.project.approvals.request(
            "PRJ-0001",
            "publication",
            requested_by="Fabiano",
            artifact_sha256=sha,
            platform="youtube",
            account="canal-teste",
        )
        self.project.approvals.approve(approval["id"], "Fabiano", note="aprovado")
        self.project.refresh()

        dry = PublishingAdapter(db_path=str(self.project.db_path)).publish(
            project_id="PRJ-0001",
            platform="youtube",
            account="canal-teste",
            artifact_sha256=sha,
            approval_id=approval["id"],
            dry_run=True,
        )
        self.assertEqual(dry["status"], "dry_run")

        with self.assertRaises(PublishingBlocked):
            PublishingAdapter(db_path=str(self.project.db_path)).publish(
                project_id="PRJ-0001",
                platform="youtube",
                account="outro",
                artifact_sha256=sha,
                approval_id=approval["id"],
                dry_run=True,
            )

        with self.assertRaises(PublishingBlocked):
            PublishingAdapter(db_path=str(self.project.db_path)).publish(
                project_id="PRJ-0001",
                platform="youtube",
                account="canal-teste",
                artifact_sha256="0" * 64,
                approval_id=approval["id"],
                dry_run=True,
            )

    def test_publish_without_publication_approval_is_blocked(self):
        sha = self.render["sha256"]
        approval = self.project.approvals.request(
            "PRJ-0001", "final_material", requested_by="Fabiano", artifact_sha256=sha
        )
        self.project.approvals.approve(approval["id"], "Fabiano")
        with self.assertRaises(PublishingBlocked):
            PublishingAdapter(db_path=str(self.project.db_path)).publish(
                project_id="PRJ-0001",
                platform="youtube",
                account="canal-teste",
                artifact_sha256=sha,
                approval_id=approval["id"],
                dry_run=True,
            )

    def test_qa_report_is_saved_in_project(self):
        reports = list((self.project.project_dir / "08_QUALITY").glob("qa_*.json"))
        self.assertEqual(len(reports), 1)
        self.assertIn("success", reports[0].read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()