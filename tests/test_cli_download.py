import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import cli_download as dl


class ParseRepoTests(unittest.TestCase):
    def test_urls_and_shortcuts(self):
        cases = {
            "https://huggingface.co/Qwen/Qwen3-0.6B": ("huggingface", "Qwen/Qwen3-0.6B", "model"),
            "https://huggingface.co/datasets/org/data": ("huggingface", "org/data", "dataset"),
            "https://modelscope.cn/models/Qwen/Qwen3-0.6B": ("modelscope", "Qwen/Qwen3-0.6B", "model"),
            "https://modelscope.cn/datasets/org/data": ("modelscope", "org/data", "dataset"),
            "hf:Qwen/Qwen3-0.6B": ("huggingface", "Qwen/Qwen3-0.6B", None),
            "ms org/repo": ("modelscope", "org/repo", None),
            "owner/repo": (None, "owner/repo", None),
            "datasets/org/data": (None, "org/data", "dataset"),
            "hf://datasets/org/data": ("huggingface", "org/data", "dataset"),
            "hf://org/model": ("huggingface", "org/model", "model"),
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                parsed = dl.parse_repo_input(raw)
                self.assertEqual((parsed.provider, parsed.repo_id, parsed.repo_type), expected)

    def test_spaces_are_rejected(self):
        with self.assertRaises(ValueError):
            dl.parse_repo_input("https://huggingface.co/spaces/org/demo")

    def test_path_traversal_repo_is_rejected_by_wizard_validation(self):
        parsed = dl.parse_repo_input("hf:owner/../repo")
        self.assertIn("..", parsed.repo_id)


class FileTreeTests(unittest.TestCase):
    def setUp(self):
        self.files = [
            dl.RepoFile("config.json"),
            dl.RepoFile("folder/a.safetensors", 1024),
            dl.RepoFile("folder/deep/b.json"),
            dl.RepoFile("folder/deep/deeper/c.bin"),
        ]

    def test_depth_limited_tree_preserves_all_files_for_selection(self):
        visible = dl.render_tree(self.files, 1)
        self.assertIn(("dir", "folder"), visible.values())
        self.assertIn(("file", "folder/a.safetensors"), visible.values())
        # Deep file paths are not removed from the underlying repository list.
        self.assertIn("folder/deep/deeper/c.bin", [x.path for x in self.files])

    def test_directory_index_selects_all_descendants(self):
        visible = {1: ("dir", "folder")}
        with patch("builtins.input", side_effect=["2", "1"]):
            selected = dl.select_files(self.files, visible)
        self.assertEqual(
            set(selected),
            {"folder/a.safetensors", "folder/deep/b.json", "folder/deep/deeper/c.bin"},
        )

    def test_glob_selection(self):
        with patch("builtins.input", side_effect=["4", "*.json", ""]):
            selected = dl.select_files(self.files, {})
        self.assertEqual(set(selected), {"config.json", "folder/deep/b.json"})

    def test_normalizes_sdk_file_entries(self):
        entries = dl.flatten_repo_listing([{"Path": "b.bin", "Size": 10}, "a.json"])
        self.assertEqual([x.path for x in entries], ["a.json", "b.bin"])
        self.assertEqual(entries[1].size, 10)



class AdapterTests(unittest.TestCase):
    def test_modelscope_list_and_download_adapter(self):
        calls = {}

        class FakeHubApi:
            def __init__(self, token=None, endpoint=None):
                calls["init"] = {"token": token, "endpoint": endpoint}

            def list_repo_files(self, repo_id, repo_type):
                calls["list"] = (repo_id, repo_type)
                return [SimpleNamespace(path="config.json", size=100)]

            def download_repo(
                self, repo_id, repo_type, revision=None, local_dir=None,
                allow_patterns=None, max_workers=4,
            ):
                calls["download"] = {
                    "repo_id": repo_id, "repo_type": repo_type,
                    "revision": revision, "local_dir": local_dir,
                    "allow_patterns": allow_patterns, "max_workers": max_workers,
                }
                return Path(local_dir)

        fake_module = types.ModuleType("modelscope_hub")
        fake_module.HubApi = FakeHubApi
        with patch.dict(sys.modules, {"modelscope_hub": fake_module}):
            adapter = dl.ModelScopeAdapter(endpoint="https://modelscope.cn", token="ms-token")
            files = adapter.list_files("org/repo", "model", "master")
            with tempfile.TemporaryDirectory() as tmp:
                task = dl.DownloadTask(
                    provider="modelscope", repo_id="org/repo", repo_type="model",
                    revision="master", output_dir=Path(tmp), endpoint="https://modelscope.cn",
                    endpoint_label="ModelScope", selected_files=["config.json"],
                    total_repo_files=1, max_workers=4, token="ms-token",
                )
                result = adapter.download(task)
        self.assertEqual(files[0].path, "config.json")
        self.assertEqual(calls["list"], ("org/repo", "model"))
        self.assertEqual(calls["download"]["allow_patterns"], ["config.json"])
        self.assertEqual(calls["download"]["revision"], "master")
        self.assertEqual(result, Path(tmp))

    def test_huggingface_list_and_download_adapter(self):
        calls = {}

        class FakeHfApi:
            def __init__(self, endpoint=None, token=None):
                calls["init"] = {"endpoint": endpoint, "token": token}

            def list_repo_files(self, repo_id, repo_type=None, revision=None, token=None):
                calls["list"] = (repo_id, repo_type, revision, token)
                return ["config.json", "weights/model.safetensors"]

        def fake_snapshot_download(**kwargs):
            calls["snapshot"] = kwargs
            return kwargs["local_dir"]

        fake_module = types.ModuleType("huggingface_hub")
        fake_module.HfApi = FakeHfApi
        fake_module.snapshot_download = fake_snapshot_download
        with patch.dict(sys.modules, {"huggingface_hub": fake_module}):
            adapter = dl.HuggingFaceAdapter("https://hf-mirror.com", token="hf-token")
            files = adapter.list_files("org/repo", "model", "main")
            with tempfile.TemporaryDirectory() as tmp:
                task = dl.DownloadTask(
                    provider="huggingface", repo_id="org/repo", repo_type="model",
                    revision="main", output_dir=Path(tmp), endpoint="https://hf-mirror.com",
                    endpoint_label="HF-Mirror", selected_files=["config.json"],
                    total_repo_files=2, max_workers=6, token="hf-token",
                )
                result = adapter.download(task)
        self.assertEqual([f.path for f in files], ["config.json", "weights/model.safetensors"])
        self.assertEqual(calls["list"], ("org/repo", "model", "main", "hf-token"))
        self.assertEqual(calls["snapshot"]["allow_patterns"], ["config.json"])
        self.assertEqual(calls["snapshot"]["endpoint"], "https://hf-mirror.com")
        self.assertEqual(result, tmp)


class StateMachineTests(unittest.TestCase):
    def test_happy_path(self):
        fsm = dl.FSM()
        sequence = [
            dl.Event.ADD_TASK,
            dl.Event.REPO_ACCEPTED,
            dl.Event.PROVIDER_SELECTED,
            dl.Event.TYPE_SELECTED,
            dl.Event.FILES_LISTED,
            dl.Event.DEPTH_SET,
            dl.Event.SELECTION_SET,
            dl.Event.CONFIG_SET,
            dl.Event.TASK_QUEUED,
        ]
        for event in sequence:
            fsm.dispatch(event)
        self.assertEqual(fsm.state, dl.State.MENU)

    def test_invalid_transition_is_rejected(self):
        with self.assertRaises(RuntimeError):
            dl.FSM().dispatch(dl.Event.DOWNLOAD_CONFIRMED)


if __name__ == "__main__":
    unittest.main(verbosity=2)
