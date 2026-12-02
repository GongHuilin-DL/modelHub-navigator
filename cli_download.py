#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Interactive ModelScope / Hugging Face repository downloader.

Python 3.10+

Features:
- Event-driven finite-state wizard
- ModelScope and Hugging Face model/dataset repositories
- URL, namespace/repo and short-prefix parsing
- Depth-limited tree view (display only; the complete file list is retained)
- Download all / selected files / folders / glob patterns
- Local output directory, revision, endpoint/mirror, worker configuration
- Queue multiple repositories in one session
- Ctrl+C exits the application with status 130

Install:
    python -m pip install -U huggingface_hub "modelscope-hub>=0.7.2"

Run:
    python cli_download.py
    python cli_download.py --repo https://huggingface.co/Qwen/Qwen3-0.6B
"""
from __future__ import annotations

import argparse
import fnmatch
import inspect
import os
import re
import sys
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, Optional
from urllib.parse import unquote, urlparse

APP_NAME = "ModelScope / Hugging Face CLI Downloader"

# Only include endpoints with a currently accessible public service/docs.
# These are third-party services, not operated by Hugging Face.
HF_ENDPOINTS: dict[str, tuple[str, str]] = {
    "0": ("Hugging Face 官方站", "https://huggingface.co"),
    "1": ("HF-Mirror", "https://hf-mirror.com"),
    "2": ("HF-Mirror.net（第三方镜像）", "https://hf-mirror.net"),
}


class State(str, Enum):
    MENU = "主菜单"
    REPO_INPUT = "输入仓库"
    PROVIDER = "选择平台"
    REPO_TYPE = "选择仓库类型"
    LISTING = "获取文件列表"
    DEPTH = "设置目录深度"
    SELECTION = "选择下载内容"
    CONFIG = "设置下载参数"
    TASK_REVIEW = "确认任务配置"
    QUEUE_REVIEW = "下载队列确认"
    DOWNLOADING = "正在下载"
    EXIT = "退出"


class Event(str, Enum):
    ADD_TASK = "新增任务"
    REPO_ACCEPTED = "仓库输入完成"
    PROVIDER_SELECTED = "平台已选择"
    TYPE_SELECTED = "仓库类型已选择"
    FILES_LISTED = "文件列表已获取"
    DEPTH_SET = "目录深度已设置"
    SELECTION_SET = "下载内容已选择"
    CONFIG_SET = "下载参数已设置"
    TASK_QUEUED = "任务已加入队列"
    DOWNLOAD_REQUESTED = "请求下载队列"
    DOWNLOAD_CONFIRMED = "确认下载"
    DOWNLOAD_FINISHED = "下载流程结束"
    CANCEL = "取消当前流程"
    VIEW_QUEUE = "查看队列"
    QUIT = "退出程序"


TRANSITIONS: dict[State, dict[Event, State]] = {
    State.MENU: {
        Event.ADD_TASK: State.REPO_INPUT,
        Event.DOWNLOAD_REQUESTED: State.QUEUE_REVIEW,
        Event.VIEW_QUEUE: State.MENU,
        Event.QUIT: State.EXIT,
    },
    State.REPO_INPUT: {
        Event.REPO_ACCEPTED: State.PROVIDER,
        Event.CANCEL: State.MENU,
        Event.QUIT: State.EXIT,
    },
    State.PROVIDER: {
        Event.PROVIDER_SELECTED: State.REPO_TYPE,
        Event.CANCEL: State.MENU,
        Event.QUIT: State.EXIT,
    },
    State.REPO_TYPE: {
        Event.TYPE_SELECTED: State.LISTING,
        Event.CANCEL: State.MENU,
        Event.QUIT: State.EXIT,
    },
    State.LISTING: {
        Event.FILES_LISTED: State.DEPTH,
        Event.CANCEL: State.MENU,
        Event.QUIT: State.EXIT,
    },
    State.DEPTH: {
        Event.DEPTH_SET: State.SELECTION,
        Event.CANCEL: State.MENU,
        Event.QUIT: State.EXIT,
    },
    State.SELECTION: {
        Event.SELECTION_SET: State.CONFIG,
        Event.CANCEL: State.MENU,
        Event.QUIT: State.EXIT,
    },
    State.CONFIG: {
        Event.CONFIG_SET: State.TASK_REVIEW,
        Event.CANCEL: State.MENU,
        Event.QUIT: State.EXIT,
    },
    State.TASK_REVIEW: {
        Event.TASK_QUEUED: State.MENU,
        Event.CANCEL: State.MENU,
        Event.QUIT: State.EXIT,
    },
    State.QUEUE_REVIEW: {
        Event.DOWNLOAD_CONFIRMED: State.DOWNLOADING,
        Event.CANCEL: State.MENU,
        Event.QUIT: State.EXIT,
    },
    State.DOWNLOADING: {
        Event.DOWNLOAD_FINISHED: State.MENU,
        Event.QUIT: State.EXIT,
    },
}


class QuitRequested(Exception):
    """Raised by the interactive prompt when the user asks to exit."""


class CancelWorkflow(Exception):
    """Raised when the user asks to return to the main menu."""


class FSM:
    """Small deterministic event-driven finite-state machine."""

    def __init__(self) -> None:
        self.state = State.MENU

    def dispatch(self, event: Event) -> State:
        if event == Event.QUIT:
            self.state = State.EXIT
            return self.state
        next_state = TRANSITIONS.get(self.state, {}).get(event)
        if next_state is None:
            raise RuntimeError(f"非法状态转换：{self.state.value} + {event.value}")
        self.state = next_state
        return self.state


@dataclass
class RepoFile:
    path: str
    size: Optional[int] = None


@dataclass
class DownloadTask:
    provider: str
    repo_id: str
    repo_type: str
    revision: Optional[str]
    output_dir: Path
    endpoint: Optional[str]
    endpoint_label: str
    selected_files: Optional[list[str]]  # None means full repository snapshot
    total_repo_files: int
    max_workers: int = 8
    token: Optional[str] = None
    status: str = "待下载"

    @property
    def file_count(self) -> int:
        return self.total_repo_files if self.selected_files is None else len(self.selected_files)


@dataclass
class ParsedRepo:
    provider: Optional[str] = None
    repo_id: Optional[str] = None
    repo_type: Optional[str] = None


def print_rule(char: str = "─", width: int = 76) -> None:
    print(char * width)


def normalize_provider(value: str) -> Optional[str]:
    v = value.strip().lower()
    aliases = {
        "ms": "modelscope", "modelscope": "modelscope", "魔搭": "modelscope",
        "hf": "huggingface", "h": "huggingface", "huggingface": "huggingface",
        "hugging face": "huggingface", "hf-hub": "huggingface",
    }
    return aliases.get(v)


def normalize_repo_type(value: str) -> Optional[str]:
    v = value.strip().lower()
    aliases = {
        "model": "model", "models": "model", "模型": "model",
        "dataset": "dataset", "datasets": "dataset", "数据集": "dataset",
    }
    return aliases.get(v)


def clean_repo_id(repo_id: str) -> str:
    repo_id = unquote(repo_id.strip().strip("/"))
    if repo_id.endswith(".git"):
        repo_id = repo_id[:-4]
    parts = [p for p in repo_id.split("/") if p]
    # Strip common UI path prefixes and branch/file views.
    if parts and parts[0].lower() in {"models", "model", "datasets", "dataset"}:
        parts = parts[1:]
    if "tree" in parts:
        parts = parts[:parts.index("tree")]
    elif "blob" in parts:
        parts = parts[:parts.index("blob")]
    if len(parts) < 2:
        return "/".join(parts)
    return "/".join(parts[:2])


def parse_repo_input(raw: str) -> ParsedRepo:
    """Parse complete URLs and provider-prefixed or bare owner/repo strings."""
    text = raw.strip()
    if not text:
        return ParsedRepo()

    # Friendly short forms: hf owner/repo, ms owner/repo, hf:owner/repo, ms:owner/repo.
    m = re.match(r"^(hf|h|huggingface|ms|modelscope)\s+(.+)$", text, re.I)
    if m:
        provider = normalize_provider(m.group(1))
        return ParsedRepo(provider, clean_repo_id(m.group(2)))

    for prefix in ("hf:", "huggingface:", "h:", "ms:", "modelscope:"):
        if text.lower().startswith(prefix) and not text.lower().startswith("hf://"):
            provider = normalize_provider(prefix[:-1])
            return ParsedRepo(provider, clean_repo_id(text[len(prefix):]))

    # HF URI syntax, e.g. hf://datasets/org/name or hf://org/name.
    if text.lower().startswith("hf://"):
        parsed = urlparse(text)
        parts = ([parsed.netloc] if parsed.netloc else []) + [p for p in parsed.path.split("/") if p]
        repo_type = None
        if parts and parts[0].lower() in {"datasets", "dataset"}:
            repo_type, parts = "dataset", parts[1:]
        elif parts and parts[0].lower() in {"models", "model"}:
            repo_type, parts = "model", parts[1:]
        else:
            repo_type = "model"
        return ParsedRepo("huggingface", clean_repo_id("/".join(parts)), repo_type)

    # Complete URL.
    if re.match(r"^https?://", text, re.I):
        u = urlparse(text)
        host = (u.hostname or "").lower()
        parts = [p for p in u.path.split("/") if p]
        if host.endswith("modelscope.cn") or host.endswith("modelscope.ai"):
            provider = "modelscope"
            repo_type = None
            if parts and parts[0].lower() in {"models", "model"}:
                repo_type, parts = "model", parts[1:]
            elif parts and parts[0].lower() in {"datasets", "dataset"}:
                repo_type, parts = "dataset", parts[1:]
            return ParsedRepo(provider, clean_repo_id("/".join(parts)), repo_type)
        if host.endswith("huggingface.co") or host.endswith("hf-mirror.com") or host.endswith("hf-mirror.net"):
            provider = "huggingface"
            # This utility targets model and dataset repositories, not Spaces.
            if parts and parts[0].lower() == "spaces":
                raise ValueError("当前 CLI 面向模型和数据集仓库，暂不支持 Hugging Face Spaces。")
            # Hugging Face model URLs use /owner/repo; dataset URLs use /datasets/owner/repo.
            repo_type = "model"
            if parts and parts[0].lower() in {"datasets", "dataset"}:
                repo_type, parts = "dataset", parts[1:]
            elif parts and parts[0].lower() in {"models", "model"}:
                repo_type, parts = "model", parts[1:]
            return ParsedRepo(provider, clean_repo_id("/".join(parts)), repo_type)
        raise ValueError(f"暂不识别该仓库网址的域名：{host or text}")

    # Also accept shorthand datasets/org/repo or models/org/repo.
    parts = [p for p in text.strip("/").split("/") if p]
    inferred_type = None
    if len(parts) >= 3 and parts[0].lower() in {"datasets", "dataset"}:
        inferred_type, parts = "dataset", parts[1:]
    elif len(parts) >= 3 and parts[0].lower() in {"models", "model"}:
        inferred_type, parts = "model", parts[1:]
    return ParsedRepo(None, clean_repo_id("/".join(parts)), inferred_type)


def ask(prompt: str, *, allow_back: bool = True, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default else ""
    try:
        value = input(f"{prompt}{suffix}\n> ").strip()
    except EOFError as exc:
        raise QuitRequested from exc
    if value.lower() in {"q", "quit", "exit", "退出"}:
        raise QuitRequested
    if allow_back and value.lower() in {"b", "back", "返回", "取消"}:
        raise CancelWorkflow
    return value if value else (default or "")


def ask_choice(
    prompt: str,
    choices: dict[str, str],
    default: Optional[str] = None,
    *,
    allow_back: bool = True,
) -> str:
    while True:
        print(prompt)
        for key, label in choices.items():
            suffix = "（默认）" if key == default else ""
            print(f"  {key}. {label}{suffix}")
        if allow_back:
            value = ask("请输入选项编号（q 退出，b 返回）", default=default)
        else:
            value = ask("请输入选项编号（q 退出）", allow_back=False, default=default)
        if value in choices:
            return value
        print("[输入无效] 请重新选择。")


def supports_keyword(func: Any, name: str) -> bool:
    try:
        sig = inspect.signature(func)
    except (TypeError, ValueError):
        return False
    return name in sig.parameters or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
    )


def call_supported(func: Any, *args: Any, **kwargs: Any) -> Any:
    """Call an SDK method, only passing keyword args supported by its signature."""
    try:
        sig = inspect.signature(func)
    except (TypeError, ValueError):
        return func(*args, **kwargs)
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
        filtered = kwargs
    else:
        filtered = {k: v for k, v in kwargs.items() if k in sig.parameters}
    return func(*args, **filtered)


def extract_path(item: Any) -> Optional[RepoFile]:
    if isinstance(item, str):
        p = item
        size = None
    elif isinstance(item, dict):
        p = None
        for key in ("Path", "path", "Name", "name", "Key", "key", "FilePath", "file_path"):
            if isinstance(item.get(key), str):
                p = item[key]
                break
        size = item.get("Size", item.get("size"))
    else:
        p = None
        for attr in ("path", "Path", "name", "Name", "file_path"):
            v = getattr(item, attr, None)
            if isinstance(v, str):
                p = v
                break
        size = getattr(item, "size", None)
    if not p:
        return None
    p = p.replace("\\", "/").lstrip("/")
    if not p or p.endswith("/") or ".." in Path(p).parts:
        return None
    try:
        size = int(size) if size is not None else None
    except (TypeError, ValueError):
        size = None
    return RepoFile(path=p, size=size)


def flatten_repo_listing(data: Any) -> list[RepoFile]:
    """Normalize SDK response formats into unique RepoFile objects."""
    if data is None:
        return []
    if isinstance(data, dict):
        for key in ("files", "Files", "data", "Data", "items", "Items", "result", "Result"):
            if key in data and isinstance(data[key], (list, tuple, dict)):
                nested = flatten_repo_listing(data[key])
                if nested:
                    return nested
        candidates: list[RepoFile] = []
        direct = extract_path(data)
        if direct:
            candidates.append(direct)
        else:
            for value in data.values():
                candidates.extend(flatten_repo_listing(value))
        data_items = candidates
    elif isinstance(data, (list, tuple, set)):
        data_items = []
        for item in data:
            direct = extract_path(item)
            if direct:
                data_items.append(direct)
            elif isinstance(item, (dict, list, tuple)):
                data_items.extend(flatten_repo_listing(item))
    else:
        direct = extract_path(data)
        data_items = [direct] if direct else []
    unique: dict[str, RepoFile] = {}
    for entry in data_items:
        if entry.path not in unique:
            unique[entry.path] = entry
        elif unique[entry.path].size is None and entry.size is not None:
            unique[entry.path] = entry
    return sorted(unique.values(), key=lambda x: x.path.lower())


class ModelScopeAdapter:
    def __init__(self, endpoint: Optional[str] = None, token: Optional[str] = None) -> None:
        try:
            from modelscope_hub import HubApi
        except ImportError:
            self.api = None
            self.hub_error = True
        else:
            self.api = HubApi(token=token or None, endpoint=endpoint or None)
            self.hub_error = False
        self.endpoint = endpoint
        self.token = token

    def list_files(self, repo_id: str, repo_type: str, revision: Optional[str]) -> list[RepoFile]:
        if self.api is not None:
            list_method = self.api.list_repo_files
            if revision and not supports_keyword(list_method, "revision"):
                print(
                    "[提示] 当前 ModelScope Hub 文件列表 API 未暴露 revision 参数；"
                    "预览树可能来自默认分支，实际下载仍按你指定的 revision 执行。"
                )
            result = call_supported(
                list_method, repo_id, repo_type,
                revision=revision, token=self.token,
            )
            files = flatten_repo_listing(result)
            if files:
                return files
        # Compatibility fallback for environments that only have the classic SDK.
        try:
            from modelscope.hub.api import HubApi as LegacyHubApi
        except ImportError as exc:
            raise RuntimeError(
                "未安装 ModelScope Hub 客户端。请执行：\n"
                "python -m pip install -U 'modelscope-hub>=0.7.2'\n"
                "如果只安装了旧版 modelscope SDK，请同时确认其 API 版本支持文件列表。"
            ) from exc
        legacy = LegacyHubApi()
        method_name = "get_model_files" if repo_type == "model" else "get_dataset_files"
        method = getattr(legacy, method_name, None)
        if method is None:
            raise RuntimeError("当前 ModelScope SDK 未提供可用的仓库文件列表 API，请升级 modelscope-hub。")
        result = call_supported(method, repo_id, revision=revision)
        files = flatten_repo_listing(result)
        if not files:
            raise RuntimeError("ModelScope 返回了空文件列表，可能是仓库类型、仓库 ID 或访问权限不正确。")
        return files

    def download(self, task: DownloadTask) -> Any:
        if self.api is not None:
            method = getattr(self.api, "download_repo", None)
            if method is not None:
                kwargs = {
                    "revision": task.revision,
                    "local_dir": str(task.output_dir),
                    "allow_patterns": task.selected_files,
                    "max_workers": task.max_workers,
                    "token": task.token,
                }
                try:
                    return call_supported(method, task.repo_id, task.repo_type, **kwargs)
                except TypeError:
                    # If a version exposes a smaller download_repo signature, use file API below.
                    pass
            if task.selected_files is not None and hasattr(self.api, "download_file"):
                result = []
                method = self.api.download_file
                for file_path in task.selected_files:
                    result.append(call_supported(
                        method, task.repo_id, task.repo_type, file_path,
                        revision=task.revision,
                        local_dir=str(task.output_dir),
                        token=task.token,
                    ))
                return result
        # Compatibility fallback to the classic SDK download functions.
        try:
            if task.repo_type == "model":
                from modelscope import snapshot_download as legacy_download
                positional_repo = {"model_id": task.repo_id, "repo_id": task.repo_id}
            else:
                from modelscope.hub.snapshot_download import dataset_snapshot_download as legacy_download
                positional_repo = {"dataset_id": task.repo_id, "repo_id": task.repo_id}
        except ImportError as exc:
            raise RuntimeError("ModelScope 下载组件不可用，请安装 modelscope-hub 或升级 modelscope。") from exc
        kwargs = {
            **positional_repo,
            "revision": task.revision,
            "local_dir": str(task.output_dir),
            "allow_patterns": task.selected_files,
            "allow_file_pattern": task.selected_files,
            "max_workers": task.max_workers,
        }
        try:
            return call_supported(legacy_download, **kwargs)
        except TypeError:
            # Some very old versions accept only the repository ID positionally.
            return call_supported(
                legacy_download, task.repo_id,
                revision=task.revision,
                local_dir=str(task.output_dir),
                allow_file_pattern=task.selected_files,
            )


class HuggingFaceAdapter:
    def __init__(self, endpoint: str, token: Optional[str] = None) -> None:
        # Set the endpoint before importing huggingface_hub: its env vars are read at import time.
        os.environ["HF_ENDPOINT"] = endpoint
        self.endpoint = endpoint
        self.token = token or None
        try:
            from huggingface_hub import HfApi
        except ImportError as exc:
            raise RuntimeError("未安装 huggingface_hub，请执行：python -m pip install -U huggingface_hub") from exc
        self.api = HfApi(endpoint=endpoint, token=self.token)

    def list_files(self, repo_id: str, repo_type: str, revision: Optional[str]) -> list[RepoFile]:
        result = call_supported(
            self.api.list_repo_files,
            repo_id,
            repo_type=repo_type,
            revision=revision,
            token=self.token,
        )
        files = flatten_repo_listing(result)
        if not files:
            raise RuntimeError("Hugging Face 返回了空文件列表，可能是仓库类型、仓库 ID 或访问权限不正确。")
        return files

    def download(self, task: DownloadTask) -> Any:
        from huggingface_hub import snapshot_download
        kwargs = {
            "repo_id": task.repo_id,
            "repo_type": task.repo_type,
            "revision": task.revision,
            "local_dir": str(task.output_dir),
            "allow_patterns": task.selected_files,
            "max_workers": task.max_workers,
            "token": task.token,
            "endpoint": task.endpoint,
        }
        return call_supported(snapshot_download, **kwargs)


def make_tree(files: Iterable[RepoFile]) -> dict[str, Any]:
    root: dict[str, Any] = {"dirs": {}, "files": []}
    for entry in files:
        parts = [p for p in entry.path.split("/") if p]
        if not parts:
            continue
        node = root
        for part in parts[:-1]:
            node = node["dirs"].setdefault(part, {"dirs": {}, "files": []})
        node["files"].append(RepoFile(entry.path, entry.size))
    return root


def count_tree(node: dict[str, Any]) -> tuple[int, int]:
    file_count = len(node["files"])
    dir_count = len(node["dirs"])
    for child in node["dirs"].values():
        child_files, child_dirs = count_tree(child)
        file_count += child_files
        dir_count += child_dirs
    return file_count, dir_count


def subtree_file_paths(node: dict[str, Any]) -> list[str]:
    paths = [f.path for f in node["files"]]
    for child in node["dirs"].values():
        paths.extend(subtree_file_paths(child))
    return paths


def human_size(num: Optional[int]) -> str:
    if num is None:
        return ""
    value = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def render_tree(files: list[RepoFile], max_depth: int) -> dict[int, tuple[str, str]]:
    """Render a tree with directory depth cap. Returns visible index -> (kind, path)."""
    tree = make_tree(files)
    visible: dict[int, tuple[str, str]] = {}
    counter = 0

    print_rule()
    print(f"仓库文件树 | 目录深度：{'不限制' if max_depth == 0 else max_depth}")
    print("说明：深度限制仅控制显示；不会改变仓库文件清单或实际可下载内容。")

    def next_id(kind: str, path: str) -> int:
        nonlocal counter
        counter += 1
        visible[counter] = (kind, path)
        return counter

    def walk(node: dict[str, Any], prefix: str, depth: int, indent: str) -> None:
        dirs = sorted(node["dirs"].items(), key=lambda x: x[0].lower())
        local_files = sorted(node["files"], key=lambda x: x.path.lower())
        for name, child in dirs:
            path = f"{prefix}/{name}".strip("/")
            idx = next_id("dir", path)
            nfiles, ndirs = count_tree(child)
            print(f"{indent}[DIR ] [{idx:>4}] {name}/  ({nfiles} 个文件，{ndirs} 个子目录)")
            if max_depth == 0 or depth + 1 < max_depth:
                walk(child, path, depth + 1, indent + "    ")
            else:
                for f in sorted(child["files"], key=lambda x: x.path.lower()):
                    fidx = next_id("file", f.path)
                    size = f"  {human_size(f.size)}" if f.size is not None else ""
                    print(f"{indent}    [FILE] [{fidx:>4}] {f.path.split('/')[-1]}{size}")
                hidden_files = sum(len(subtree_file_paths(d)) for d in child["dirs"].values())
                hidden_dirs = len(child["dirs"])
                if hidden_dirs:
                    print(f"{indent}    ... 深层目录已折叠：{hidden_dirs} 个直接子目录，{hidden_files} 个文件")
        for f in local_files:
            idx = next_id("file", f.path)
            size = f"  {human_size(f.size)}" if f.size is not None else ""
            print(f"{indent}[FILE] [{idx:>4}] {f.path.split('/')[-1]}{size}")

    walk(tree, "", 0, "")
    print_rule()
    print(f"文件总数：{len(files)}；目录总数：{count_tree(tree)[1]}")
    return visible


def parse_csv(value: str) -> list[str]:
    raw = re.split(r"[,;\n]+", value)
    return [x.strip().strip("'").strip('"') for x in raw if x.strip()]


def select_files(files: list[RepoFile], visible: dict[int, tuple[str, str]]) -> Optional[list[str]]:
    """Returns None for all; otherwise selected exact file paths."""
    paths = [f.path for f in files]
    path_set = set(paths)
    print("下载内容选择方式：")
    print("  1. 下载整个仓库的全部文件")
    print("  2. 根据目录树编号选择文件/文件夹（支持多个编号）")
    print("  3. 手动输入文件路径或文件夹路径")
    print("  4. 使用 Glob 通配符筛选文件")
    while True:
        mode = ask("选择下载方式", default="1")
        if mode == "1":
            return None
        if mode == "2":
            print("可输入多个编号，例如：1,3,8。选择目录编号时会递归选择目录中的全部文件。")
            raw = ask("请输入编号")
            selected: set[str] = set()
            try:
                indexes = [int(x) for x in parse_csv(raw)]
            except ValueError:
                print("编号格式错误。")
                continue
            invalid = False
            for idx in indexes:
                if idx not in visible:
                    print(f"编号不存在：{idx}")
                    invalid = True
                    break
                kind, path = visible[idx]
                if kind == "file":
                    selected.add(path)
                else:
                    prefix = path.rstrip("/") + "/"
                    selected.update(p for p in paths if p.startswith(prefix))
            if invalid:
                continue
            if selected:
                return sorted(selected)
            print("没有选中任何文件，请重试。")
            continue
        if mode == "3":
            print("可输入文件路径、目录路径，多个路径用逗号分隔。目录会递归选择其下所有文件。")
            print("示例：config.json, text_encoder/, transformer/ 或 subdir/model.safetensors")
            raw = ask("请输入仓库内相对路径")
            selected: set[str] = set()
            missing: list[str] = []
            for item in parse_csv(raw):
                item = item.replace("\\", "/").strip("/").removeprefix("./")
                if item in path_set:
                    selected.add(item)
                else:
                    prefix = item + "/"
                    matches = [p for p in paths if p.startswith(prefix)]
                    if matches:
                        selected.update(matches)
                    else:
                        missing.append(item)
            if missing:
                print("以下路径没有匹配到仓库文件：" + ", ".join(missing))
            if selected:
                return sorted(selected)
            print("没有匹配到文件，请重试。")
            continue
        if mode == "4":
            print("输入一个或多个 Glob 模式，例如：*.safetensors, *.json, tokenizer/*")
            include_raw = ask("Include 模式")
            patterns = parse_csv(include_raw)
            if not patterns:
                print("至少输入一个 Include 模式。")
                continue
            exclude_raw = ask("Exclude 模式（可留空）", allow_back=True, default="")
            excludes = parse_csv(exclude_raw)
            selected = [p for p in paths if any(fnmatch.fnmatchcase(p, pat) for pat in patterns)]
            if excludes:
                selected = [p for p in selected if not any(fnmatch.fnmatchcase(p, pat) for pat in excludes)]
            if selected:
                print(f"模式匹配到 {len(selected)} 个文件。")
                return sorted(set(selected))
            print("当前模式没有匹配到文件，请重试。")
            continue
        print("请输入 1、2、3 或 4。")


def select_provider(parsed: ParsedRepo, preset: Optional[str]) -> str:
    if preset:
        provider = normalize_provider(preset)
        if not provider:
            raise ValueError(f"无法识别平台：{preset}")
        if parsed.provider and parsed.provider != provider:
            raise ValueError(
                f"仓库网址属于 {parsed.provider}，但 --provider 指定了 {provider}；"
                "请检查输入，避免访问错误平台。"
            )
        return provider
    if parsed.provider:
        return parsed.provider
    choice = ask_choice("无法仅凭 owner/repo 判断仓库平台，请选择：", {
        "1": "ModelScope / 魔搭", "2": "Hugging Face",
    })
    return "modelscope" if choice == "1" else "huggingface"


def select_repo_type(parsed: ParsedRepo, preset: Optional[str]) -> str:
    if preset:
        repo_type = normalize_repo_type(preset)
        if not repo_type:
            raise ValueError(f"无法识别仓库类型：{preset}")
        if parsed.repo_type and parsed.repo_type != repo_type:
            raise ValueError(
                f"仓库网址可判断类型为 {parsed.repo_type}，但参数指定了 {repo_type}；"
                "请检查 --type。"
            )
        return repo_type
    if parsed.repo_type:
        return parsed.repo_type
    choice = ask_choice("请选择仓库类型：", {"1": "模型仓库", "2": "数据集仓库"}, default="1")
    return "model" if choice == "1" else "dataset"


def select_hf_endpoint(preset: Optional[str]) -> tuple[str, str]:
    if preset:
        key = preset.lower()
        if key in {"official", "hf", "huggingface", "0"}:
            label, endpoint = HF_ENDPOINTS["0"]
            return endpoint, label
        if key in HF_ENDPOINTS:
            label, endpoint = HF_ENDPOINTS[key]
            return endpoint, label
        endpoint = preset.rstrip("/")
        if not endpoint.startswith("https://"):
            raise ValueError("自定义 Hugging Face endpoint 必须使用 https:// 地址。")
        return endpoint, "自定义镜像/端点"
    print("Hugging Face 下载端点：")
    for key, (label, endpoint) in HF_ENDPOINTS.items():
        print(f"  {key}. {label}  [{endpoint}]")
    print("  c. 自定义 HTTPS 镜像地址")
    while True:
        value = ask("请选择端点", default="0").lower()
        if value in HF_ENDPOINTS:
            label, endpoint = HF_ENDPOINTS[value]
            return endpoint, label
        if value == "c":
            custom = ask("请输入自定义 HTTPS endpoint").rstrip("/")
            if custom.startswith("https://"):
                return custom, "自定义镜像/端点"
        print("无效选择。")


def create_adapter(provider: str, endpoint: Optional[str], token: Optional[str]) -> Any:
    if provider == "modelscope":
        # Avoid changing global process env when an explicit endpoint is passed.
        if endpoint:
            os.environ["MODELSCOPE_ENDPOINT"] = endpoint
        return ModelScopeAdapter(endpoint=endpoint, token=token)
    if not endpoint:
        endpoint = "https://huggingface.co"
    return HuggingFaceAdapter(endpoint=endpoint, token=token)


def make_output_default(provider: str, repo_id: str) -> Path:
    safe_id = repo_id.replace("/", "__")
    return Path("downloads") / provider / safe_id


class DownloaderApp:
    def __init__(self, args: argparse.Namespace) -> None:
        self.fsm = FSM()
        self.queue: list[DownloadTask] = []
        self.args = args

    def _task_wizard(self, initial_repo: Optional[str] = None) -> None:
        self.fsm.dispatch(Event.ADD_TASK)
        raw = initial_repo or ask("请输入仓库完整网址或仓库 ID（例如 owner/repo、hf:owner/repo、ms:owner/repo）")
        try:
            parsed = parse_repo_input(raw)
        except ValueError as exc:
            print(f"[提示] {exc}")
            provider_choice = ask_choice(
                "无法从该地址自动识别平台，请手动补充平台：",
                {"1": "ModelScope / 魔搭", "2": "Hugging Face"},
            )
            provider = "modelscope" if provider_choice == "1" else "huggingface"
            repo_id_manual = ask("请输入仓库 ID（owner/repository_name）")
            parsed = ParsedRepo(provider=provider, repo_id=clean_repo_id(repo_id_manual))
        if (
            not parsed.repo_id
            or "/" not in parsed.repo_id
            or len(parsed.repo_id.split("/")) != 2
            or any(part in {"", ".", ".."} for part in parsed.repo_id.split("/"))
            or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", parsed.repo_id)
        ):
            raise ValueError("仓库 ID 格式不正确，应为 owner/repository_name，且不能包含路径穿越字符。")
        self.fsm.dispatch(Event.REPO_ACCEPTED)

        provider = select_provider(parsed, self.args.provider)
        self.fsm.dispatch(Event.PROVIDER_SELECTED)
        repo_type = select_repo_type(parsed, self.args.repo_type)
        self.fsm.dispatch(Event.TYPE_SELECTED)

        revision = self.args.revision or ask(
            "指定分支、Tag 或 Commit（直接回车使用平台默认版本）",
            default="",
        ) or None

        endpoint: Optional[str]
        endpoint_label: str
        if provider == "huggingface":
            endpoint, endpoint_label = select_hf_endpoint(self.args.mirror)
            token = os.environ.get("HF_TOKEN") or None
        else:
            endpoint = os.environ.get("MODELSCOPE_ENDPOINT", "https://modelscope.cn")
            endpoint_label = "ModelScope 默认/指定站点"
            token = os.environ.get("MODELSCOPE_API_TOKEN") or None

        print("\n正在连接仓库并获取文件列表……")
        adapter = create_adapter(provider, endpoint, token)
        files = adapter.list_files(parsed.repo_id, repo_type, revision)
        if not files:
            raise RuntimeError("仓库文件列表为空。")
        self.fsm.dispatch(Event.FILES_LISTED)

        print(f"已获取 {len(files)} 个文件。")
        max_depth = self.args.depth
        if max_depth is None:
            raw_depth = ask("目录树显示深度（0 表示不限制；默认 3）", default="3")
            try:
                max_depth = int(raw_depth)
                if max_depth < 0:
                    raise ValueError
            except ValueError:
                print("深度必须是大于等于 0 的整数，已使用默认值 3。")
                max_depth = 3
        self.fsm.dispatch(Event.DEPTH_SET)

        visible = render_tree(files, max_depth)
        selected_files = select_files(files, visible)
        self.fsm.dispatch(Event.SELECTION_SET)

        default_output = make_output_default(provider, parsed.repo_id)
        output_raw = self.args.output or ask("本地保存目录", default=str(default_output))
        output_dir = Path(output_raw).expanduser().resolve()
        workers_raw = ask("并行下载线程数（建议 4～8）", default=str(self.args.workers or 8))
        try:
            workers = max(1, min(32, int(workers_raw)))
        except ValueError:
            workers = 8
            print("线程数无效，使用默认值 8。")

        task = DownloadTask(
            provider=provider,
            repo_id=parsed.repo_id,
            repo_type=repo_type,
            revision=revision,
            output_dir=output_dir,
            endpoint=endpoint,
            endpoint_label=endpoint_label,
            selected_files=selected_files,
            total_repo_files=len(files),
            max_workers=workers,
            token=token,
        )
        self.fsm.dispatch(Event.CONFIG_SET)
        self._print_task(task, files)
        choice = ask_choice("是否将此任务加入下载队列？", {"1": "加入队列", "2": "取消"}, default="1")
        if choice == "1":
            self.queue.append(task)
            self.fsm.dispatch(Event.TASK_QUEUED)
            print("[完成] 任务已加入队列。你可以继续添加不同平台或不同仓库的任务。")
        else:
            self.fsm.dispatch(Event.CANCEL)
            print("已取消当前任务。")

    def _print_task(self, task: DownloadTask, files: list[RepoFile]) -> None:
        print_rule("═")
        print("下载任务配置确认")
        print_rule("═")
        print(f"平台          : {task.provider}")
        print(f"仓库 ID       : {task.repo_id}")
        print(f"仓库类型      : {task.repo_type}")
        print(f"Revision      : {task.revision or '(平台默认分支)'}")
        print(f"下载范围      : {'整个仓库' if task.selected_files is None else '指定文件/目录'}")
        print(f"文件数量      : {task.file_count} / {task.total_repo_files}")
        print(f"保存目录      : {task.output_dir}")
        print(f"下载端点      : {task.endpoint_label}")
        if task.provider == "huggingface":
            print(f"镜像地址      : {task.endpoint}")
            if task.endpoint != "https://huggingface.co":
                print("安全提醒      : 第三方镜像并非 Hugging Face 官方服务；私有/Gated 仓库请确认镜像的认证支持和可信度。")
        print(f"并行线程      : {task.max_workers}")
        if task.selected_files is not None:
            print("选中文件：")
            for path in task.selected_files[:25]:
                print(f"  - {path}")
            if len(task.selected_files) > 25:
                print(f"  ... 另有 {len(task.selected_files) - 25} 个文件")
        print_rule("═")

    def show_queue(self) -> None:
        if not self.queue:
            print("下载队列为空。")
            return
        print_rule()
        print(f"下载队列：{len(self.queue)} 个任务")
        for i, task in enumerate(self.queue, 1):
            print(
                f"{i}. [{task.status}] {task.provider}:{task.repo_type}/{task.repo_id} | "
                f"{task.file_count} 个文件 | {task.output_dir}"
            )
        print_rule()

    def download_queue(self) -> None:
        pending = [task for task in self.queue if task.status in {"待下载", "失败，可重试"}]
        if not pending:
            print("没有待下载任务。")
            return
        self.fsm.dispatch(Event.DOWNLOAD_REQUESTED)
        print_rule("═")
        print(f"即将执行 {len(pending)} 个下载任务。")
        for i, task in enumerate(pending, 1):
            print(f"{i}. {task.provider}:{task.repo_type}/{task.repo_id} -> {task.output_dir} ({task.file_count} 个文件)")
        print_rule("═")
        choice = ask_choice("是否开始下载？", {"1": "确认下载全部待处理任务", "2": "取消，返回主菜单"}, default="1")
        if choice != "1":
            self.fsm.dispatch(Event.CANCEL)
            return
        self.fsm.dispatch(Event.DOWNLOAD_CONFIRMED)

        for index, task in enumerate(pending, 1):
            print_rule("═")
            print(f"任务 {index}/{len(pending)}：{task.repo_id}")
            print(f"目标目录：{task.output_dir}")
            task.output_dir.mkdir(parents=True, exist_ok=True)
            try:
                adapter = create_adapter(task.provider, task.endpoint, task.token)
                result = adapter.download(task)
                task.status = "已完成"
                print(f"[完成] {task.repo_id}")
                if result is not None:
                    print(f"SDK 返回：{result}")
            except KeyboardInterrupt:
                print("\n[中断] 收到 Ctrl+C，程序即将退出。已完成的文件通常会保留，重新运行可按 SDK 能力续传。")
                raise
            except Exception as exc:  # Keep later queued tasks available.
                task.status = "失败，可重试"
                print(f"[失败] {task.repo_id}: {type(exc).__name__}: {exc}")
                print("请检查仓库 ID、权限、Token、镜像可用性、磁盘空间和网络，再重试该任务。")
        self.fsm.dispatch(Event.DOWNLOAD_FINISHED)
        print_rule("═")
        print("本轮下载任务处理结束。失败任务仍保留在队列中，后续可以重新排队或重启程序后重试。")

    def run(self) -> int:
        if self.args.repo:
            try:
                self._task_wizard(initial_repo=self.args.repo)
            except CancelWorkflow:
                if self.fsm.state != State.MENU:
                    self.fsm.dispatch(Event.CANCEL)
            except QuitRequested:
                self.fsm.dispatch(Event.QUIT)
                print("程序已退出。")
                return 0
            except Exception as exc:
                print(f"[错误] {type(exc).__name__}: {exc}")
                if self.fsm.state not in {State.MENU, State.EXIT}:
                    self.fsm.dispatch(Event.CANCEL)
            if self.args.yes and self.queue:
                # --yes skips the final queue confirmation only; task selection remains interactive.
                self.fsm.dispatch(Event.DOWNLOAD_REQUESTED)
                self.fsm.dispatch(Event.DOWNLOAD_CONFIRMED)
                for task in list(self.queue):
                    if task.status not in {"待下载", "失败，可重试"}:
                        continue
                    task.output_dir.mkdir(parents=True, exist_ok=True)
                    try:
                        adapter = create_adapter(task.provider, task.endpoint, task.token)
                        result = adapter.download(task)
                        task.status = "已完成"
                        print(f"[完成] {task.repo_id}: {result}")
                    except KeyboardInterrupt:
                        raise
                    except Exception as exc:
                        task.status = "失败，可重试"
                        print(f"[失败] {task.repo_id}: {exc}")
                self.fsm.dispatch(Event.DOWNLOAD_FINISHED)

        while self.fsm.state != State.EXIT:
            print("\n" + "=" * 76)
            print(APP_NAME)
            print(f"当前状态：{self.fsm.state.value}")
            print("=" * 76)
            choice = ask_choice("请选择操作：", {
                "1": "新增模型/数据集仓库任务",
                "2": "查看下载队列",
                "3": "开始下载所有待处理任务",
                "4": "退出程序",
            }, allow_back=False)
            if choice == "1":
                try:
                    self._task_wizard()
                except CancelWorkflow:
                    self.fsm.dispatch(Event.CANCEL)
                    print("已返回主菜单。")
                except QuitRequested:
                    self.fsm.dispatch(Event.QUIT)
                except Exception as exc:
                    print(f"[错误] {type(exc).__name__}: {exc}")
                    if self.fsm.state not in {State.MENU, State.EXIT}:
                        self.fsm.dispatch(Event.CANCEL)
            elif choice == "2":
                self.fsm.dispatch(Event.VIEW_QUEUE)
                self.show_queue()
            elif choice == "3":
                try:
                    self.download_queue()
                except CancelWorkflow:
                    if self.fsm.state != State.MENU:
                        self.fsm.dispatch(Event.CANCEL)
                except QuitRequested:
                    self.fsm.dispatch(Event.QUIT)
            elif choice == "4":
                self.fsm.dispatch(Event.QUIT)
        print("程序已退出。")
        return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="交互式 ModelScope / Hugging Face 模型与数据集仓库下载器",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog=(
            "示例：\n"
            "  python cli_download.py\n"
            "  python cli_download.py --repo https://huggingface.co/Qwen/Qwen3-0.6B\n"
            "  python cli_download.py --repo ms:Qwen/Qwen3-0.6B --provider modelscope --type model\n"
        ),
    )
    parser.add_argument("--repo", help="预填仓库 URL 或 owner/repo；仍会进入交互式文件选择")
    parser.add_argument("--provider", choices=["modelscope", "huggingface"], help="指定平台")
    parser.add_argument("--type", dest="repo_type", choices=["model", "dataset"], help="指定仓库类型")
    parser.add_argument("--revision", help="分支、Tag 或 Commit")
    parser.add_argument("--output", help="本地保存目录")
    parser.add_argument("--depth", type=int, help="文件树最大显示目录深度；0 表示不限制")
    parser.add_argument("--mirror", help="HF 端点：official、1、2 或自定义 HTTPS URL")
    parser.add_argument("--workers", type=int, default=8, help="并行下载线程数（默认 8，最大 32）")
    parser.add_argument("--yes", action="store_true", help="跳过最终下载队列确认；仍保留文件范围交互选择")
    args = parser.parse_args()
    if args.depth is not None and args.depth < 0:
        parser.error("--depth 必须大于等于 0")
    if args.workers < 1:
        parser.error("--workers 必须大于等于 1")
    return args


def main() -> int:
    args = build_parser()
    app = DownloaderApp(args)
    try:
        return app.run()
    except QuitRequested:
        if app.fsm.state != State.EXIT:
            app.fsm.dispatch(Event.QUIT)
        print("程序已退出。")
        return 0
    except KeyboardInterrupt:
        if app.fsm.state != State.EXIT:
            app.fsm.dispatch(Event.QUIT)
        print("\n[中断] 已收到 Ctrl+C，程序退出。")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
