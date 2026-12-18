"""Testes de contratos: Task, Result, Timeline e Projeto (schemas + semântica)."""

import unittest

from avp.contracts import (
    ContractError,
    make_result,
    make_task,
    validate_project,
    validate_result,
    validate_task,
    validate_timeline_semantics,
)
from avp.timeline import build_timeline


VALID_PROJECT = {
    "project_id": "PRJ-0001",
    "client": "Cliente Teste",
    "project_type": "commercial_video",
    "objective": "Apresentar produto",
    "workflow": {
        "current_stage": "briefing",
        "approval_required": True,
        "publication_approved": False,
    },
}


class ContractTests(unittest.TestCase):
    def test_valid_task_is_accepted(self):
        task = make_task(
            "TASK-001",
            "PRJ-0001",
            "research",
            "research_report",
            client_id="CLI-00000001",
            required_outputs=["research_report"],
        )
        validate_task(task)
        self.assertEqual(task["status"], "pending")

    def test_invalid_task_id_pattern(self):
        with self.assertRaises(ContractError):
            make_task("TASK-ABC", "PRJ-0001", "research", "research_report")

    def test_invalid_status(self):
        task = make_task("TASK-001", "PRJ-0001", "research", "research_report")
        task["status"] = "done"
        with self.assertRaises(ContractError):
            validate_task(task)

    def test_missing_required_task_field(self):
        task = make_task("TASK-001", "PRJ-0001", "research", "research_report")
        task.pop("assigned_to")
        with self.assertRaises(ContractError):
            validate_task(task)

    def test_result_enum_and_required(self):
        result = make_result("TASK-001", "research", "completed", decisions=["usou fontes abertas"])
        validate_result(result)
        self.assertFalse(result["requires_human_approval"])

        bad = dict(result, status="maybe")
        with self.assertRaises(ContractError):
            validate_result(bad)

        with self.assertRaises(ContractError):
            validate_result({"task_id": "TASK-001", "status": "completed"})

    def test_assumptions_are_preserved_separately(self):
        result = make_result(
            "TASK-001",
            "research",
            "needs_approval",
            requires_human_approval=True,
            assumptions=["o público pode ser maior do que o planejado"],
        )
        self.assertTrue(result["requires_human_approval"])
        self.assertEqual(len(result["assumptions"]), 1)

    def test_timeline_valid(self):
        timeline = build_timeline(
            "PRJ-0001",
            {"width": 1920, "height": 1080, "fps": 30, "audio_sample_rate": 48000},
            [
                {
                    "id": "v1",
                    "type": "video",
                    "clips": [
                        {"scene_id": "S1", "asset": "AST-0001", "start": 0, "duration": 2},
                        {"scene_id": "S2", "asset": "AST-0001", "start": 2, "duration": 3},
                    ],
                },
                {
                    "id": "a1",
                    "type": "audio",
                    "clips": [
                        {"scene_id": "S1", "asset": "AST-0002", "start": 0, "duration": 5},
                    ],
                },
            ],
        )
        summary = validate_timeline_semantics(timeline.to_dict())
        self.assertEqual(summary["total_duration"], 5.0)
        self.assertEqual(summary["clips"], 3)

    def test_timeline_overlap_is_rejected(self):
        timeline = {
            "project_id": "PRJ-0001",
            "profile": {"width": 1920, "height": 1080, "fps": 30},
            "tracks": [
                {
                    "id": "v1",
                    "type": "video",
                    "clips": [
                        {"scene_id": "S1", "asset": "AST-0001", "start": 0, "duration": 3},
                        {"scene_id": "S2", "asset": "AST-0001", "start": 2, "duration": 2},
                    ],
                }
            ],
        }
        with self.assertRaises(ContractError) as context:
            validate_timeline_semantics(timeline, resolver=lambda asset: asset)
        self.assertIn("sobreposição", str(context.exception).lower())

    def test_timeline_zero_duration_is_rejected(self):
        timeline = {
            "project_id": "PRJ-0001",
            "profile": {"width": 1920, "height": 1080, "fps": 30},
            "tracks": [
                {
                    "id": "v1",
                    "type": "video",
                    "clips": [{"scene_id": "S1", "asset": "AST-0001", "start": 0, "duration": 0}],
                }
            ],
        }
        with self.assertRaises(ContractError):
            validate_timeline_semantics(timeline, resolver=lambda asset: asset)

    def test_timeline_missing_asset_is_rejected(self):
        timeline = {
            "project_id": "PRJ-0001",
            "profile": {"width": 1920, "height": 1080, "fps": 30},
            "tracks": [
                {
                    "id": "v1",
                    "type": "video",
                    "clips": [{"scene_id": "S1", "asset": "AST-9999", "start": 0, "duration": 2}],
                }
            ],
        }
        with self.assertRaises(ContractError) as context:
            validate_timeline_semantics(timeline, resolver=lambda asset: None)
        self.assertIn("AST-9999", str(context.exception))

    def test_timeline_negative_volume_is_rejected(self):
        timeline = {
            "project_id": "PRJ-0001",
            "profile": {"width": 1920, "height": 1080, "fps": 30},
            "tracks": [
                {
                    "id": "v1",
                    "type": "video",
                    "clips": [{"scene_id": "S1", "asset": "AST-0001", "start": 0, "duration": 2, "volume": 0}],
                }
            ],
        }
        with self.assertRaises(ContractError):
            validate_timeline_semantics(timeline, resolver=lambda asset: asset)

    def test_project_requires_workflow(self):
        bad = {k: v for k, v in VALID_PROJECT.items() if k != "workflow"}
        with self.assertRaises(ContractError):
            validate_project(bad)


if __name__ == "__main__":
    unittest.main()