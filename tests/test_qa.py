"""Testes de QA: sucesso, needs_review por quadros pretos, falha sem áudio/arquivo."""

import tempfile
import unittest
from pathlib import Path

from avp.qa import qa_exit_code, run_qa
from tests.media import make_media


class QATests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_good_video_passes(self):
        video = make_media(self.dir / "good.mp4", seconds=3)
        report = run_qa(
            video,
            expected={"width": 320, "height": 240, "fps": 25, "duration": 3.0, "aspect_ratio": "4/3"},
        )
        self.assertEqual(report["status"], "success", report["failed_checks"] + report["warnings"])
        self.assertEqual(qa_exit_code("success"), 0)

    def test_black_frames_generate_needs_review(self):
        video = make_media(self.dir / "black.mp4", seconds=3, color="black")
        report = run_qa(video, expected={"width": 320, "height": 240, "fps": 25, "duration": 3.0})
        self.assertEqual(report["status"], "needs_review")
        self.assertEqual(qa_exit_code("needs_review"), 2)
        self.assertTrue(any("pretos" in c["name"] for c in report["warnings"]))

    def test_missing_audio_fails(self):
        video = make_media(self.dir / "silent.mp4", seconds=2, audio=False)
        report = run_qa(video, expected={"width": 320, "height": 240, "fps": 25, "duration": 2.0})
        self.assertEqual(report["status"], "failed")
        self.assertTrue(any(c["name"] == "audio_stream" and c["status"] == "fail" for c in report["checks"]))
        self.assertEqual(qa_exit_code("failed"), 1)

    def test_corrupt_file_fails(self):
        broken = self.dir / "broken.mp4"
        broken.write_text("isto não é um vídeo", encoding="utf-8")
        report = run_qa(broken, expected={"width": 320, "height": 240, "fps": 25, "duration": 2.0})
        self.assertEqual(report["status"], "failed")
        self.assertEqual(qa_exit_code("failed"), 1)

    def test_editorial_failure_dominates(self):
        video = make_media(self.dir / "good2.mp4", seconds=2)
        report = run_qa(
            video,
            expected={"width": 320, "height": 240, "fps": 25, "duration": 2.0},
            checklist=[
                {"name": "legenda em português", "passed": True},
                {"name": "logo final", "passed": False, "detail": "logo ausente"},
            ],
        )
        self.assertEqual(report["status"], "failed")
        self.assertTrue(any(c["name"] == "editorial: logo final" for c in report["failed_checks"]))


if __name__ == "__main__":
    unittest.main()