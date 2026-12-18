"""Testes do adaptador FFmpeg: render, validação de saída e cache determinístico."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from avp.ffmpeg_adapter import FFmpegAdapter, FFmpegConfig, RenderError
from avp.timeline import build_timeline
from tests.media import make_media


PROFILE = {"width": 320, "height": 240, "fps": 25, "audio_sample_rate": 48000}


def two_clip_timeline() -> dict:
    return build_timeline(
        "PRJ-0001",
        PROFILE,
        [
            {
                "id": "v1",
                "type": "video",
                "clips": [
                    {"scene_id": "S1", "asset": "AST-0001", "start": 0, "duration": 2},
                    {"scene_id": "S2", "asset": "AST-0001", "start": 2, "duration": 2},
                ],
            },
            {
                "id": "a1",
                "type": "audio",
                "clips": [
                    {"scene_id": "S1", "asset": "AST-0001", "start": 0, "duration": 2},
                    {"scene_id": "S2", "asset": "AST-0001", "start": 2, "duration": 2},
                ],
            },
        ],
    ).to_dict()


class FFmpegAdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.media = make_media(self.dir / "source.mp4", seconds=4)
        self.adapter = FFmpegAdapter(FFmpegConfig(cache_dir=self.dir / ".render_cache"))
        self.timeline = two_clip_timeline()

    def test_render_produces_expected_video(self):
        output = self.dir / "out.mp4"
        result = self.adapter.render(
            self.timeline, output, preset="preview", resolver=lambda asset: str(self.media)
        )
        self.assertTrue(output.is_file())
        self.assertFalse(result["cached"])
        self.assertGreater(result["size"], 0)

        info = self.adapter.probe(output)
        self.assertEqual(info["width"], 320)
        self.assertEqual(info["height"], 240)
        self.assertAlmostEqual(info["duration"], 4.0, delta=0.5)
        self.assertTrue(info["has_audio"])

        check = self.adapter.validate_output(
            output, expected={"width": 320, "height": 240, "fps": 25, "duration": 4.0}
        )
        self.assertTrue(check["ok"], [c for c in check["checks"] if not c["ok"]])

    def test_second_render_is_cached_by_plan_hash(self):
        first = self.dir / "first.mp4"
        second = self.dir / "second.mp4"
        result_one = self.adapter.render(self.timeline, first, preset="preview", resolver=lambda a: str(self.media))
        result_two = self.adapter.render(
            self.timeline, second, preset="preview", resolver=lambda a: str(self.media), overwrite=False
        )
        self.assertEqual(result_one["plan_hash"], result_two["plan_hash"])
        self.assertTrue(result_two["cached"])
        self.assertEqual(second.stat().st_size, first.stat().st_size)

    def test_missing_asset_aborts_render(self):
        with self.assertRaises(RenderError) as context:
            self.adapter.render(self.timeline, self.dir / "x.mp4", resolver=lambda asset: None)
        self.assertIn("assets não encontrados", str(context.exception).lower())

    def test_validate_output_detects_wrong_resolution(self):
        output = self.dir / "out.mp4"
        self.adapter.render(self.timeline, output, preset="preview", resolver=lambda a: str(self.media))
        check = self.adapter.validate_output(
            output, expected={"width": 1920, "height": 1080, "fps": 25, "duration": 4.0}
        )
        self.assertFalse(check["ok"])
        self.assertTrue(any(c["name"] == "resolution" and not c["ok"] for c in check["checks"]))

    def test_rejects_audio_only_asset_in_video_track(self):
        audio_only = self.dir / "audio.wav"
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-c:a", "pcm_s16le", str(audio_only)],
            check=True,
            capture_output=True,
        )
        timeline = {
            "project_id": "PRJ-0001",
            "profile": PROFILE,
            "tracks": [
                {
                    "id": "v1",
                    "type": "video",
                    "clips": [{"scene_id": "S1", "asset": "AST-AUDIO", "start": 0, "duration": 2}],
                }
            ],
        }
        with self.assertRaises(RenderError) as context:
            self.adapter.render(timeline, self.dir / "bad.mp4", resolver=lambda a: str(audio_only))
        self.assertIn("sem vídeo", str(context.exception).lower())


if __name__ == "__main__":
    unittest.main()