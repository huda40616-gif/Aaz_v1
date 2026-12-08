import hashlib
import unittest

from agents.build import BuildImplementer, BuildProposalError
from agents.models import PlanStep, ROLE_IMPLEMENTATION_MAP
from agents.reviewer import Reviewer


class BuildProposalTests(unittest.TestCase):
    def setUp(self):
        self.build = BuildImplementer()

    def make_step(self, *, tool="write_file", path="result.txt", content="synthetic"):
        return PlanStep(
            id="step-1",
            description="Create a new file",
            tool=tool,
            arguments={"path": path, "content": content},
        )

    def test_proposal_contains_metadata_only_and_reviewer_accepts(self):
        proposal = self.build.propose(
            task_id="task-01",
            step=self.make_step(),
        )

        self.assertEqual(proposal.operation, "CREATE")
        self.assertEqual(proposal.path, "result.txt")
        self.assertEqual(proposal.content_bytes, len(b"synthetic"))
        self.assertEqual(
            proposal.content_sha256,
            hashlib.sha256(b"synthetic").hexdigest(),
        )
        self.assertNotIn("synthetic", str(proposal.to_dict()))
        self.assertEqual(Reviewer().review_proposal(proposal).status, "PASS")
        self.assertEqual(
            ROLE_IMPLEMENTATION_MAP["build"],
            "agents.build.BuildImplementer (proposal-only)",
        )

    def test_non_write_tool_is_not_a_build_proposal(self):
        with self.assertRaises(BuildProposalError):
            self.build.propose(
                task_id="task-synthetic",
                step=self.make_step(tool="edit_file"),
            )

    def test_absolute_and_traversal_paths_are_rejected(self):
        for path in (
            "/outside.txt",
            "../outside.txt",
            "safe/../../outside.txt",
            ".env.local",
            ".",
        ):
            with self.subTest(path=path):
                with self.assertRaises(BuildProposalError):
                    self.build.propose(
                        task_id="task-synthetic",
                        step=self.make_step(path=path),
                    )

    def test_empty_content_and_unknown_arguments_are_rejected(self):
        with self.assertRaises(BuildProposalError):
            self.build.propose(
                task_id="task-synthetic",
                step=self.make_step(content=" \t\n"),
            )
        step = self.make_step()
        step.arguments["overwrite"] = True
        with self.assertRaises(BuildProposalError):
            self.build.propose(task_id="task-synthetic", step=step)
        with self.assertRaises(BuildProposalError):
            self.build.propose(
                task_id="task-synthetic",
                step=self.make_step(content="API_KEY=synthetic-value"),
            )


if __name__ == "__main__":
    unittest.main()
