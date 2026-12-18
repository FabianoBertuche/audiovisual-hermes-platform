"""Teste do modo 'só texto': script -> cenas geradas -> vídeo -> QA (sem narração)."""

import json
import tempfile
import unittest
from pathlib import Path

from avp.brief_video import render_brief_video
from avp.errors import AVPError
from avp.ffmpeg_adapter import FFmpegAdapter

SCRIPT = {
    "title": "Teste do motor",
    "width": 640,
    "height": 640,
    "fps": 25,
    "scenes": [
        {"headline": "Cena 1", "text": "Primeira cena gerada a partir de texto.", "seconds": 2, "color": "#1b263b"},
        {"headline": "Cena 2", "text": "Segunda cena, também sem imagem de entrada.", "seconds": 2, "color": "#0f4c5c"},
    ],
}


class BriefVideoTests(unittest.TestCase):
    def test_render_from_text_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "script.json"
            script.write_text(json.dumps(SCRIPT), encoding="utf-8")
            output = root / "out.mp4"

            result = render_brief_video(script, output, voice="off")

            self.assertTrue(output.is_file())
            self.assertEqual(result["voice"], "off")
            self.assertEqual(result["scenes"], 2)
            self.assertEqual(result["qa_status"], "success", result["qa_report"].get("warnings"))

            info = FFmpegAdapter().probe(output)
            self.assertEqual(info["width"], 640)
            self.assertEqual(info["height"], 640)
            self.assertAlmostEqual(info["duration"], 4.0, delta=0.6)

    def test_script_requires_scenes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "broken.json"
            script.write_text(json.dumps({"scenes": []}), encoding="utf-8")
            with self.assertRaises(AVPError):
                render_brief_video(script, root / "out.mp4", voice="off")


if __name__ == "__main__":
    unittest.main()