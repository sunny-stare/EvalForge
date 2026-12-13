import json
import tempfile
import unittest
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from evalforge.artifacts import _sync_directory, record_replay


class ArtifactTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.dataset = root / "dataset.jsonl"
        self.config = root / "config.json"
        self.output = root / "run"
        case = dict(id="sample", category="test", prompt="", expected="yes", grader="exact", tags=[])
        self.dataset.write_bytes((json.dumps(case) + "\r\n").encode())
        self.config.write_bytes(b'{"sample": "yes"}\r\n')

    def test_artifact_provenance(self) -> None:
        metadata = record_replay(self.dataset, self.config, self.output)
        manifest = json.loads((self.output / "manifest.json").read_bytes())
        results = (self.output / manifest["results"]).read_bytes()
        self.assertEqual(manifest["results_sha256"], sha256(results).hexdigest())
        rows = results.splitlines()
        self.assertEqual(len(rows), manifest["records"])
        self.assertEqual(len(rows), 1)
        row = json.loads(rows[0])
        self.assertEqual(row["run_id"], manifest["run_id"])
        self.assertEqual(manifest["run_id"], metadata.run_id)
        self.assertEqual(row["case_id"], "sample")
        self.assertEqual(row["case_id"], row["grade"]["case_id"])
        self.assertEqual(row["case_id"], row["response"]["case_id"])
        self.assertEqual(row["grade"]["status"], "pass")
        self.assertEqual(row["response"]["text"], "yes")
        for field in ("input_tokens", "output_tokens", "cost_usd", "latency_seconds"):
            self.assertIsNone(row["response"][field])
        self.assertEqual(manifest["dataset_sha256"], sha256(self.dataset.read_bytes()).hexdigest())
        self.assertEqual(manifest["config_sha256"], sha256(self.config.read_bytes()).hexdigest())
        self.assertEqual(manifest["provider"], "replay")
        self.assertIsNone(manifest["seed"])
        for field in ("started_at", "finished_at"):
            self.assertEqual(datetime.fromisoformat(manifest[field]).tzinfo, UTC)

    def test_failed_manifest_publication_leaves_run_incomplete(self) -> None:
        with patch.object(Path, "replace", side_effect=OSError("output failure")):
            with self.assertRaisesRegex(OSError, "output failure"):
                record_replay(self.dataset, self.config, self.output)
        self.assertFalse((self.output / "manifest.json").exists())

    def test_failed_results_sync_leaves_run_incomplete(self) -> None:
        with (patch("evalforge.artifacts._sync_directory"),
              patch("evalforge.artifacts.os.fsync", side_effect=OSError("sync failure"))):
            with self.assertRaisesRegex(OSError, "sync failure"):
                record_replay(self.dataset, self.config, self.output)
        self.assertFalse((self.output / "manifest.json").exists())

    def test_failed_final_sync_removes_completion_marker(self) -> None:
        with patch("evalforge.artifacts._sync_directory",
                   side_effect=[None, None, OSError("sync failure"), None]) as sync:
            with self.assertRaisesRegex(OSError, "sync failure"):
                record_replay(self.dataset, self.config, self.output)
        self.assertEqual(sync.call_count, 4)
        self.assertFalse((self.output / "manifest.json").exists())

    def test_sync_skips_ancestors_above_existing_output_parent(self) -> None:
        new_parent = self.output.parent / "new"
        output = new_parent / "nested" / "run"
        with patch("evalforge.artifacts._sync_directory") as sync:
            record_replay(self.dataset, self.config, output)
        self.assertEqual(
            [call.args[0] for call in sync.call_args_list],
            [self.output.parent, new_parent, output.parent, output, output],
        )
        self.assertEqual(sync.call_args_list[0].kwargs, {"allow_unreadable": True})
        self.assertEqual(sync.call_args_list[1].kwargs, {"allow_unreadable": False})

    def test_existing_write_only_parent_can_skip_directory_sync(self) -> None:
        parent = self.output.parent
        with (patch("evalforge.artifacts.os.name", "posix"),
              patch("evalforge.artifacts.os.open", side_effect=PermissionError("read denied"))):
            _sync_directory(parent, allow_unreadable=True)
            with self.assertRaises(PermissionError):
                _sync_directory(parent)

    def test_existing_output_is_preserved(self) -> None:
        metadata = record_replay(self.dataset, self.config, self.output)
        with self.assertRaises(FileExistsError):
            record_replay(self.dataset, self.config, self.output)
        manifest = json.loads((self.output / "manifest.json").read_bytes())
        self.assertEqual(manifest["run_id"], metadata.run_id)
