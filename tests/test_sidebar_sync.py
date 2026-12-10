import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "sidebar_sync.py"


class TestSidebarSync(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sidebar_sync_test_"))
        self.data_dir = self.tmp / "data"
        self.main_t = self.tmp / "main.jsonl"
        self.sub_t = self.tmp / "sub.jsonl"
        self.side_t = self.tmp / "side.jsonl"

        self.ws_a = str(self.tmp / "workspace_a")
        self.ws_b = str(self.tmp / "workspace_b")

        self.main_t.write_text(
            json.dumps(
                {
                    "step_index": 0,
                    "source": "USER_EXPLICIT",
                    "type": "USER_INPUT",
                    "content": "<USER_REQUEST>\nMain question\n</USER_REQUEST>",
                }
            )
            + "\n"
            + json.dumps(
                {
                    "step_index": 1,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "content": "Main answer",
                }
            )
            + "\n",
            encoding="utf-8",
        )

        self.sub_t.write_text(
            json.dumps(
                {
                    "step_index": 0,
                    "source": "SYSTEM",
                    "type": "SYSTEM_MESSAGE",
                    "content": "Subagent task",
                }
            )
            + "\n"
            + json.dumps(
                {
                    "step_index": 1,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "content": "Subagent result",
                }
            )
            + "\n",
            encoding="utf-8",
        )

        self.long_answer = ("Detailed derivation line. " * 140) + "[END_MARKER]"
        self.side_t.write_text(
            json.dumps(
                {
                    "step_index": 441,
                    "source": "USER_EXPLICIT",
                    "type": "USER_INPUT",
                    "content": (
                        "<USER_REQUEST>\n@[Quote] How is this calculated?\n</USER_REQUEST>\n"
                        "<ADDITIONAL_METADATA>\n@[Quote] is a [Text Block]:\nStop Hook\n</ADDITIONAL_METADATA>"
                    ),
                }
            )
            + "\n"
            + json.dumps(
                {
                    "step_index": 443,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "content": self.long_answer,
                }
            )
            + "\n"
            + json.dumps(
                {
                    "step_index": 444,
                    "source": "USER_EXPLICIT",
                    "type": "USER_INPUT",
                    "content": "<USER_REQUEST>\nAnd what about edge cases?\n</USER_REQUEST>",
                }
            )
            + "\n"
            + json.dumps(
                {
                    "step_index": 446,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "content": "Edge cases fail open safely.",
                }
            )
            + "\n",
            encoding="utf-8",
        )

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_hook(self, mode: str, payload: dict) -> dict:
        env = dict(os.environ)
        env["SIDEBAR_SYNC_DATA_DIR"] = str(self.data_dir)
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), mode],
            input=json.dumps(payload, ensure_ascii=False),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            env=env,
        )
        # Verify pure 7-bit ASCII JSON output (Windows codepage safe)
        proc.stdout.encode("ascii")
        return json.loads(proc.stdout)

    def test_full_end_to_end_flow_and_isolation(self):
        # 1. Main pre on empty queue -> {}
        r1 = self.run_hook(
            "pre",
            {
                "conversationId": "main-1",
                "workspacePaths": [self.ws_a],
                "transcriptPath": str(self.main_t),
                "invocationNum": 0,
                "initialNumSteps": 440,
            },
        )
        self.assertEqual(r1, {})

        # 2. Subagent stop ignored
        r2 = self.run_hook(
            "stop",
            {
                "conversationId": "sub-1",
                "workspacePaths": [self.ws_a],
                "transcriptPath": str(self.sub_t),
            },
        )
        self.assertEqual(r2, {})

        # 3. Sidebar stop records both turns
        r3 = self.run_hook(
            "stop",
            {
                "conversationId": "side-1",
                "workspacePaths": [self.ws_a],
                "transcriptPath": str(self.side_t),
            },
        )
        self.assertEqual(r3, {})

        # 4. Different workspace receives nothing
        r4 = self.run_hook(
            "pre",
            {
                "conversationId": "main-other",
                "workspacePaths": [self.ws_b],
                "transcriptPath": str(self.main_t),
                "invocationNum": 0,
                "initialNumSteps": 10,
            },
        )
        self.assertEqual(r4, {})

        # 5. Subagent pre receives nothing and does not consume queue
        r5 = self.run_hook(
            "pre",
            {
                "conversationId": "sub-1",
                "workspacePaths": [self.ws_a],
                "transcriptPath": str(self.sub_t),
                "invocationNum": 0,
                "initialNumSteps": 0,
            },
        )
        self.assertEqual(r5, {})

        # 6. invocationNum != 0 is gated out
        r6 = self.run_hook(
            "pre",
            {
                "conversationId": "main-1",
                "workspacePaths": [self.ws_a],
                "transcriptPath": str(self.main_t),
                "invocationNum": 1,
                "initialNumSteps": 440,
            },
        )
        self.assertEqual(r6, {})

        # 7. Main pre (invocationNum == 0) receives full verbatim sync
        r7 = self.run_hook(
            "pre",
            {
                "conversationId": "main-1",
                "workspacePaths": [self.ws_a],
                "transcriptPath": str(self.main_t),
                "invocationNum": 0,
                "initialNumSteps": 440,
            },
        )
        self.assertIn("injectSteps", r7)
        msg = r7["injectSteps"][0]["ephemeralMessage"]
        self.assertIn("<SIDEBAR_SYNC>", msg)
        self.assertIn("Stop Hook", msg)
        self.assertIn("[END_MARKER]", msg)
        self.assertIn("Edge cases fail open safely.", msg)
        self.assertIn("Synced 2 sidebar Q&A(s)", msg)

        # 8. Subsequent turn is deduplicated
        r8 = self.run_hook(
            "pre",
            {
                "conversationId": "main-1",
                "workspacePaths": [self.ws_a],
                "transcriptPath": str(self.main_t),
                "invocationNum": 0,
                "initialNumSteps": 450,
            },
        )
        self.assertEqual(r8, {})

    def test_summary_and_question_only_config_modes(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "config.json").write_text(
            json.dumps({"sync_mode": "question_only", "show_badge": False, "language": "zh"}),
            encoding="utf-8",
        )
        self.run_hook(
            "stop",
            {
                "conversationId": "side-q",
                "workspacePaths": [self.ws_a],
                "transcriptPath": str(self.side_t),
            },
        )
        r = self.run_hook(
            "pre",
            {
                "conversationId": "main-q",
                "workspacePaths": [self.ws_a],
                "transcriptPath": str(self.main_t),
                "invocationNum": 0,
                "initialNumSteps": 440,
            },
        )
        msg = r["injectSteps"][0]["ephemeralMessage"]
        self.assertIn("How is this calculated?", msg)
        self.assertNotIn("[END_MARKER]", msg)
        self.assertNotIn("🔗", msg)

    def test_doctor_and_clear_cli(self):
        env = dict(os.environ)
        env["SIDEBAR_SYNC_DATA_DIR"] = str(self.data_dir)
        self.run_hook(
            "stop",
            {
                "conversationId": "side-cli",
                "workspacePaths": [self.ws_a],
                "transcriptPath": str(self.side_t),
            },
        )
        doc = subprocess.run(
            [sys.executable, str(SCRIPT), "--doctor"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            env=env,
        )
        report = json.loads(doc.stdout)
        self.assertEqual(report["queue_pending"], 2)

        subprocess.run(
            [sys.executable, str(SCRIPT), "--clear"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            env=env,
        )
        doc2 = subprocess.run(
            [sys.executable, str(SCRIPT), "--doctor"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            env=env,
        )
        self.assertEqual(json.loads(doc2.stdout)["queue_pending"], 0)


if __name__ == "__main__":
    unittest.main()
