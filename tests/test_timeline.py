"""Testes da timeline própria e do modelo de clipe/cena."""

import unittest

from avp.contracts import ContractError
from avp.timeline import Clip, Timeline, Track, build_timeline


PROFILE = {"width": 1080, "height": 1920, "fps": 30, "audio_sample_rate": 48000}


class TimelineTests(unittest.TestCase):
    def test_duration_and_assets(self):
        timeline = build_timeline(
            "PRJ-0001",
            PROFILE,
            [
                {
                    "id": "v1",
                    "type": "video",
                    "clips": [
                        {"scene_id": "S1", "asset": "AST-0001", "start": 0, "duration": 2.5},
                        {"scene_id": "S2", "asset": "AST-0002", "start": 2.5, "duration": 1.5},
                    ],
                }
            ],
        )
        self.assertEqual(timeline.duration(), 4.0)
        self.assertEqual(timeline.assets(), ["AST-0001", "AST-0002"])

    def test_add_clip_rejects_overlap(self):
        timeline = build_timeline(
            "PRJ-0001",
            PROFILE,
            [
                {
                    "id": "v1",
                    "type": "video",
                    "clips": [{"scene_id": "S1", "asset": "AST-0001", "start": 0, "duration": 2}],
                }
            ],
        )
        with self.assertRaises(ContractError):
            timeline.add_clip(
                "v1",
                scene_id="S2",
                asset="AST-0002",
                start=1.9,
                duration=2,
            )

    def test_add_clip_appends_and_recalculates(self):
        timeline = build_timeline(
            "PRJ-0001",
            PROFILE,
            [
                {
                    "id": "v1",
                    "type": "video",
                    "clips": [{"scene_id": "S1", "asset": "AST-0001", "start": 0, "duration": 2}],
                }
            ],
        )
        timeline.add_clip(
            "v1",
            scene_id="S2",
            asset="AST-0002",
            start=2,
            duration=3,
            source_in=1,
            volume=0.5,
            effects=["fade_in"],
        )
        self.assertEqual(timeline.duration(), 5.0)
        clip = timeline.clips()[-1]
        self.assertIsInstance(clip, Clip)
        self.assertEqual(clip.source_in, 1.0)
        self.assertEqual(clip.volume, 0.5)
        self.assertEqual(clip.effects, ["fade_in"])

    def test_unknown_track_raises(self):
        timeline = build_timeline(
            "PRJ-0001",
            PROFILE,
            [
                {
                    "id": "v1",
                    "type": "video",
                    "clips": [{"scene_id": "S1", "asset": "AST-0001", "start": 0, "duration": 1}],
                }
            ],
        )
        with self.assertRaises(ContractError):
            timeline.add_clip(
                "a1",
                scene_id="S1",
                asset="AST-0002",
                start=0,
                duration=1,
            )

    def test_invalid_track_type(self):
        with self.assertRaises(ContractError):
            Timeline.from_dict(
                {
                    "project_id": "PRJ-0001",
                    "profile": PROFILE,
                    "tracks": [{"id": "x1", "type": "subtitles", "clips": []}],
                }
            )

    def test_roundtrip_dict(self):
        timeline = build_timeline(
            "PRJ-0001",
            PROFILE,
            [
                {
                    "id": "v1",
                    "type": "video",
                    "clips": [{"scene_id": "S1", "asset": "AST-0001", "start": 0, "duration": 2}],
                }
            ],
        )
        restored = Timeline.from_dict(timeline.to_dict())
        self.assertEqual(restored.duration(), 2.0)
        self.assertEqual(restored.tracks[0].id, "v1")


if __name__ == "__main__":
    unittest.main()