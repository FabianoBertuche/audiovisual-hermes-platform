"""Testes dos gates de aprovação e do bloqueio de publicação."""

import tempfile
import unittest
from pathlib import Path

from avp.approvals import ApprovalStateError
from avp.errors import ApprovalRequired, PublishingBlocked
from avp.project import Project
from avp.publishing import PublishingAdapter

SHA_A = "a" * 64
SHA_B = "b" * 64


class ApprovalFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Project.create(
            Path(self.tmp.name),
            "Cliente Teste",
            "Campanha Teste",
            "commercial_video",
            project_id="PRJ-0001",
        )
        self.service = self.project.approvals

    def _approve_publication(self, sha: str = SHA_A, platform: str = "youtube", account: str = "canal") -> str:
        approval = self.service.request(
            "PRJ-0001",
            "publication",
            requested_by="Fabiano",
            artifact_sha256=sha,
            platform=platform,
            account=account,
        )
        decided = self.service.approve(approval["id"], "Fabiano", note="aprovado no review")
        return decided["id"]

    def test_publication_blocked_without_approval(self):
        ok, reason = self.service.check_publication("PRJ-0001", SHA_A, "youtube", "canal")
        self.assertFalse(ok)
        self.assertIn("sem publicação aprovada", reason)

        with self.assertRaises(PublishingBlocked):
            PublishingAdapter(db_path=str(self.project.db_path)).publish(
                project_id="PRJ-0001",
                platform="youtube",
                account="canal",
                artifact_sha256=SHA_A,
                dry_run=True,
            )

    def test_publication_requires_matching_version_and_account(self):
        approval_id = self._approve_publication(SHA_A, "youtube", "canal")

        ok, _ = self.service.check_publication("PRJ-0001", SHA_A, "youtube", "canal")
        self.assertTrue(ok)

        ok_other_account, _ = self.service.check_publication("PRJ-0001", SHA_A, "youtube", "outro")
        self.assertFalse(ok_other_account)

        ok_other_version, _ = self.service.check_publication("PRJ-0001", SHA_B, "youtube", "canal")
        self.assertFalse(ok_other_version)

        ok_other_platform, _ = self.service.check_publication("PRJ-0001", SHA_A, "instagram", "canal")
        self.assertFalse(ok_other_platform)

        result = PublishingAdapter(db_path=str(self.project.db_path)).publish(
            project_id="PRJ-0001",
            platform="youtube",
            account="canal",
            artifact_sha256=SHA_A,
            approval_id=approval_id,
            dry_run=True,
        )
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(result["artifact_sha256"], SHA_A)

    def test_dry_run_with_wrong_account_is_blocked(self):
        approval_id = self._approve_publication(SHA_A, "youtube", "canal")
        with self.assertRaises(PublishingBlocked):
            PublishingAdapter(db_path=str(self.project.db_path)).publish(
                project_id="PRJ-0001",
                platform="youtube",
                account="outro",
                artifact_sha256=SHA_A,
                approval_id=approval_id,
                dry_run=True,
            )

    def test_preview_approval_does_not_authorize_publish(self):
        approval = self.service.request(
            "PRJ-0001", "preview", requested_by="Fabiano", artifact_sha256=SHA_A
        )
        self.service.approve(approval["id"], "Fabiano")
        ok, _ = self.service.check_publication("PRJ-0001", SHA_A, "youtube", "canal")
        self.assertFalse(ok)

    def test_double_decision_is_rejected(self):
        approval = self.service.request(
            "PRJ-0001", "preview", requested_by="Fabiano", artifact_sha256=SHA_A
        )
        self.service.approve(approval["id"], "Fabiano")
        with self.assertRaises(ApprovalStateError):
            self.service.approve(approval["id"], "Fabiano")

    def test_publish_requires_publication_gate_not_final_material(self):
        final = self.service.request(
            "PRJ-0001",
            "final_material",
            requested_by="Fabiano",
            artifact_sha256=SHA_A,
        )
        self.service.approve(final["id"], "Fabiano")
        with self.assertRaises(ApprovalRequired):
            self.service.require_gate("PRJ-0001", "publication", artifact_sha256=SHA_A)


if __name__ == "__main__":
    unittest.main()