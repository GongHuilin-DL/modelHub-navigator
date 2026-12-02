# ModelHub Navigator

**An interactive model and dataset repository downloader for ModelScope and Hugging Face**

ModelHub Navigator is a Python command-line tool for browsing model and dataset repositories on ModelScope and Hugging Face, then downloading either an entire repository or a selected set of files. It brings repository identification, file-tree browsing, file selection, download configuration, and multi-task queuing into a single interactive workflow.

The goal is to make cross-platform repository browsing and selective downloads straightforward without requiring users to memorize two different sets of SDK APIs and command-line options.

> **Project scope:** This README documents the ModelHub Navigator application itself. For platform-specific SDKs, official CLIs, cache locations, mirrors, and download mechanisms, see the separate guides:
> - [ModelScope and Hugging Face Download Guide (English)](docs/model_download_guide_zh_EN.md)
> - [ModelScope 与 Hugging Face 下载指南（简体中文）](docs/model_download_guide_zh_CN.md)

---

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Quick Start](#quick-start)
- [Workflow](#workflow)
- [Supported Repository Inputs](#supported-repository-inputs)
- [Selecting Files](#selecting-files)
- [Command-Line Options](#command-line-options)
- [Configuration and Authentication](#configuration-and-authentication)
- [Project Structure](#project-structure)
- [Design Overview](#design-overview)
- [Tests](#tests)
- [Troubleshooting](#troubleshooting)
- [Known Limitations](#known-limitations)
- [Contributing](#contributing)

## Features

| Feature | Description |
|---|---|
| Two platforms | Supports ModelScope and Hugging Face |
| Repository types | Supports model and dataset repositories |
| Input parsing | Accepts platform URLs, `owner/repo`, and `hf:` / `ms:` shortcuts |
| Repository browsing | Retrieves repository file listings and renders a directory tree |
| Display-depth control | Limits the displayed tree depth without truncating the underlying file index or selectable files |
| Flexible selection | Download all files, select tree entries, enter repository paths, or use Glob patterns |
| Download configuration | Configure revision, local output directory, Hugging Face endpoint, and worker count |
| Multi-task queue | Add repositories from either platform to one queue and execute them sequentially |
| Pre-download review | Shows platform, repository, revision, file count, output path, and endpoint before execution |
| Interactive controls | Supports going back, cancelling the current workflow, and exiting with `q`, `quit`, `exit`, or `Ctrl+C` |
| SDK compatibility | Adapts calls to supported SDK method signatures and includes a legacy ModelScope SDK fallback path |

## Requirements

- Python 3.10 or later
- Network access to the target repository
- ModelScope repositories: `modelscope-hub`; the compatibility fallback may use the legacy `modelscope` SDK
- Hugging Face repositories: `huggingface_hub`

This project downloads repository files; it does not load or run models. PyTorch, Transformers, Diffusers, ROCm, and CUDA are generally unnecessary. Install those frameworks separately in the environment used by your downstream workflow, if needed.

## Quick Start

### 1. Get the project

```bash
git clone https://github.com/GongHuilin-DL/modelHub-navigator.git
cd modelhub-navigator
```

If you downloaded a ZIP archive, extract it and change to the directory containing `cli_download.py`.

### 2. Create an isolated Python environment (recommended)

With Conda:

```bash
conda create -n modelhub-navigator python=3.11 -y
conda activate modelhub-navigator
```

Or use Python's built-in virtual environment:

```bash
python -m venv .venv

# Windows PowerShell
.\.venv\Scripts\Activate.ps1

# Linux / macOS
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The current `requirements.txt` contains:

```text
huggingface_hub>=1.0.0
modelscope-hub>=0.7.2
```

### 4. Run the application

```bash
python cli_download.py
```

You can pre-fill a repository URL. The application will still guide you through file selection and task configuration:

```bash
python cli_download.py --repo https://huggingface.co/Qwen/Qwen3-0.6B
```

Show command-line help:

```bash
python cli_download.py --help
```

## Workflow

The application uses an interactive wizard to configure each download task. A typical session follows these steps:

1. Enter a repository URL or repository ID.
2. Detect the platform and repository type, or select them manually when they cannot be inferred.
3. Specify a revision (branch, tag, or commit), or use the platform's default revision.
4. Retrieve the repository file listing and build a directory tree.
5. Set the maximum displayed tree depth.
6. Choose the full repository or a subset of files.
7. Set the local output directory and download worker count.
8. Review the task summary and add the task to the queue.
9. Add more repositories or inspect the queue.
10. Confirm and execute queued downloads in order.

### Main menu

The main menu provides four operations:

- **Add a model/dataset repository task** — start the task wizard.
- **View download queue** — inspect queued tasks, statuses, file counts, and output paths.
- **Start all pending downloads** — confirm and execute pending tasks.
- **Exit** — close the current session.

### Directory-tree depth

The depth setting controls only how many directory levels are printed in the terminal. It does not remove entries from the complete file index retrieved from the repository. For example, deeper folders may be collapsed at depth `2`, but their files can still be selected by entering a repository-relative path or using a Glob pattern.

Use `0` for unlimited display depth.

## Supported Repository Inputs

The application accepts the following input forms:

| Input form | Example | Behavior |
|---|---|---|
| Hugging Face URL | `https://huggingface.co/Qwen/Qwen3-0.6B` | Detects the platform and model type |
| Hugging Face dataset URL | `https://huggingface.co/datasets/Salesforce/wikitext` | Detects the dataset type |
| ModelScope URL | `https://modelscope.cn/models/Qwen/Qwen3-0.6B` | Detects the platform and model type |
| ModelScope dataset URL | `https://modelscope.cn/datasets/AI-ModelScope/Chinese-Text-Classification` | Detects the dataset type |
| Platform prefix | `hf:Qwen/Qwen3-0.6B`, `ms:Qwen/Qwen3-0.6B` | Explicitly selects a platform |
| Prefix with a space | `hf Qwen/Qwen3-0.6B`, `ms Qwen/Qwen3-0.6B` | Explicitly selects a platform |
| Repository ID | `Qwen/Qwen3-0.6B` | Prompts for the platform |
| HF URI | `hf://datasets/org/repo` | Accepts the `hf://` form |

The current tool targets model and dataset repositories. Hugging Face Spaces are not supported.

## Selecting Files

After retrieving the repository file listing, choose one of four selection modes.

### 1. Download the entire repository

Downloads the complete repository snapshot for the selected revision.

### 2. Select entries by directory-tree index

Enter one or more indices, for example:

```text
1,3,8
```

- Selecting a file index includes that file.
- Selecting a directory index recursively includes all files under that directory.

### 3. Enter repository-relative paths

Enter file or directory paths separated by commas:

```text
config.json, tokenizer/, transformer/model.safetensors
```

Directory paths recursively match all files below them. Paths must be relative to the repository root.

### 4. Use Glob patterns

Enter one or more Include patterns, followed by optional Exclude patterns:

```text
Include: *.safetensors, *.json
Exclude: *.bin, *.gguf
```

The application matches the patterns against repository file paths and uses the resulting set as the download scope.

## Command-Line Options

| Option | Description | Default / Example |
|---|---|---|
| `--repo` | Pre-fill a repository URL or `owner/repo`; the interactive wizard still runs | `--repo hf:Qwen/Qwen3-0.6B` |
| `--provider` | Select `modelscope` or `huggingface` | `--provider huggingface` |
| `--type` | Select `model` or `dataset` | `--type model` |
| `--revision` | Branch, tag, or commit | `--revision main` |
| `--output` | Local output directory | `--output ./downloads/Qwen3` |
| `--depth` | Maximum directory-tree display depth; `0` means unlimited | `--depth 3` |
| `--mirror` | Hugging Face endpoint: `official`, `1`, `2`, or a custom HTTPS URL | `--mirror official` |
| `--workers` | Download worker count, limited by the application to 1–32 | `--workers 8` |
| `--yes` | Skip the final queue confirmation; file selection remains interactive | `--yes` |
| `-h`, `--help` | Display help | `python cli_download.py --help` |

Examples:

```bash
# Pre-fill a Hugging Face repository URL
python cli_download.py --repo https://huggingface.co/Qwen/Qwen3-0.6B

# Specify platform, repository type, revision, and output directory
python cli_download.py \
  --repo Qwen/Qwen3-0.6B \
  --provider huggingface \
  --type model \
  --revision main \
  --output ./downloads/Qwen3 \
  --workers 8

# Use a Hugging Face mirror and skip the final queue confirmation
python cli_download.py \
  --repo hf:Qwen/Qwen3-0.6B \
  --mirror 1 \
  --yes
```

**Note:** `--yes` skips only the final download-queue confirmation. Repository selection and file-scope selection remain interactive, so this is not a fully non-interactive batch interface.

## Configuration and Authentication

### Hugging Face

The application reads `HF_TOKEN` as the access token. A token is usually unnecessary for public repositories. Private or gated repositories require a token with the appropriate permissions.

Windows PowerShell (current session):

```powershell
$env:HF_TOKEN = "hf_xxxxxxxxxxxxxxxxx"
python .\cli_download.py
```

Linux / macOS:

```bash
export HF_TOKEN="hf_xxxxxxxxxxxxxxxxx"
python cli_download.py
```

The application offers the official endpoint, built-in third-party mirrors, and a custom HTTPS endpoint. Third-party mirrors are not operated by Hugging Face. Evaluate their trustworthiness, synchronization status, and authentication support before use. For private or gated repositories, prefer the official endpoint unless the mirror's authentication behavior is known and trusted.

### ModelScope

The application reads `MODELSCOPE_API_TOKEN` as the access token and `MODELSCOPE_ENDPOINT` as an optional endpoint. If no endpoint is configured, the application uses its default endpoint.

Windows PowerShell:

```powershell
$env:MODELSCOPE_API_TOKEN = "your-token"
python .\cli_download.py
```

Linux / macOS:

```bash
export MODELSCOPE_API_TOKEN="your-token"
python cli_download.py
```

### Security recommendations

- Do not hard-code tokens in source files, README documents, commit history, or public logs.
- Do not publish terminal screenshots or debug output containing tokens.
- Use tokens with the minimum permissions required for the task.
- Do not send privileged credentials to untrusted third-party mirrors.

## Project Structure

```text
modelhub-navigator/
├── cli_download.py                 # Interactive command-line downloader
├── requirements.txt                # Python runtime dependencies
├── README.md                       # English project documentation
├── README_zh_CN.md                 # Simplified Chinese project documentation
├── model_download_guide_zh_CN.md   # Chinese platform download guide
├── model_download_guide_zh_EN.md   # English platform download guide
└── tests/
    └── test_cli_download.py        # Unit tests
```

If a release archive does not include the two separate download guides, obtain them from the project's documentation directory or the corresponding release. Keep the relative links valid by placing the guide files alongside the README files.

## Design Overview

### Adapter layer

Platform-specific repository listing and download operations are encapsulated in adapters:

- `ModelScopeAdapter` — prefers `modelscope_hub.HubApi` and can fall back to the legacy ModelScope SDK compatibility path when needed.
- `HuggingFaceAdapter` — uses `huggingface_hub.HfApi` to retrieve repository file listings and `snapshot_download()` to download files.

The shared `RepoFile` data structure normalizes file paths and optional file sizes. `DownloadTask` stores the platform, repository type, revision, output directory, endpoint, selected file scope, worker count, and task status for one download task.

### Event-driven finite-state machine

The interactive workflow is managed by an event-driven finite-state machine (FSM). Its main states are:

| State | Responsibility |
|---|---|
| `MENU` | Add tasks, view the queue, start downloads, or exit |
| `REPO_INPUT` | Accept and validate a repository identifier |
| `PROVIDER` | Select or confirm the platform |
| `REPO_TYPE` | Select a model or dataset repository |
| `LISTING` | Retrieve the repository file listing |
| `DEPTH` | Configure directory-tree display depth |
| `SELECTION` | Select the full repository or a subset of files |
| `CONFIG` | Configure download parameters |
| `TASK_REVIEW` | Review the task summary and add it to the queue |
| `QUEUE_REVIEW` | Review and confirm pending tasks |
| `DOWNLOADING` | Execute downloads in queue order |
| `EXIT` | Terminate the application |

Invalid state transitions are rejected so that events cannot be dispatched from an inappropriate stage of the workflow.

```mermaid
stateDiagram-v2
    [*] --> MENU
    MENU --> REPO_INPUT: ADD_TASK
    REPO_INPUT --> PROVIDER: REPO_ACCEPTED
    PROVIDER --> REPO_TYPE: PROVIDER_SELECTED
    REPO_TYPE --> LISTING: TYPE_SELECTED
    LISTING --> DEPTH: FILES_LISTED
    DEPTH --> SELECTION: DEPTH_SET
    SELECTION --> CONFIG: SELECTION_SET
    CONFIG --> TASK_REVIEW: CONFIG_SET
    TASK_REVIEW --> MENU: TASK_QUEUED
    MENU --> QUEUE_REVIEW: DOWNLOAD_REQUESTED
    QUEUE_REVIEW --> DOWNLOADING: DOWNLOAD_CONFIRMED
    DOWNLOADING --> MENU: DOWNLOAD_FINISHED
    MENU --> EXIT: QUIT
```

## Tests

Run the test suite from the project root:

```bash
python -m unittest discover -s tests -v
```

The current tests cover:

- Repository URL, platform-prefix, and shorthand parsing;
- Rejection of Hugging Face Spaces and repository-ID validation behavior;
- Separation of displayed tree depth from the complete file index;
- Recursive directory selection and Glob matching;
- Normalization of SDK file-list responses;
- Mocked ModelScope and Hugging Face adapter calls;
- Valid FSM transitions and rejection of invalid transitions.

Tests use mocked objects. They do not contact remote repositories and do not verify downloads against real accounts, tokens, mirrors, or network conditions.

## Troubleshooting

### Failed to retrieve the repository file listing

Check the following:

1. The repository URL or `owner/repo` ID is correct.
2. The selected platform and repository type match the repository.
3. The repository is public, or the configured token has sufficient access.
4. The requested revision exists.
5. The network and selected endpoint are available.

### 401 / 403

These errors are commonly related to private or gated repository access, missing/expired/underprivileged tokens, or mirror authentication limitations. Confirm account access on the platform's official website, then check the corresponding environment variable.

### 404

Verify the repository ID, repository type, and revision. When using a mirror, also check whether the target repository has been synchronized.

### Interrupted downloads

The application exits when it receives `Ctrl+C`. Completed files are usually retained. When the same repository and output directory are used again, reuse or resume behavior depends on the underlying SDK, its version, and the selected endpoint. Do not assume that every mirror and file type guarantees lossless resume.

### Download completed, but the model cannot be loaded

This tool downloads repository files; it does not validate model architecture, weight completeness, or inference-framework compatibility. Check the model card, configuration files, weight formats, license, and framework versions in your runtime environment.

## Known Limitations

- The current application is an interactive CLI, not a GUI or a background service with persistent configuration.
- The download queue exists only in the current Python process. Queue configuration is not automatically persisted after the application exits.
- Tasks are executed sequentially. `--workers` configures the underlying download call for one repository; it does not run multiple repository tasks concurrently.
- `--yes` skips only the final queue confirmation; repository and file selection remain interactive.
- Hugging Face Spaces are not supported.
- Support for revision parameters in ModelScope file-list APIs varies by SDK version. If the listing API does not support a revision, the preview tree may reflect the default branch even though the selected revision is still passed to the download call.
- Reuse and resume behavior after interruption depends on the underlying SDK, file type, and endpoint.
- Availability, synchronization delays, authentication support, and service policies of third-party mirrors are outside this project's control.

## Contributing

Issues and pull requests for bug reports, feature requests, and code improvements are welcome. Before submitting a change:

1. Reproduce the issue in an isolated Python environment.
2. Include the operating system, Python version, dependency versions, and platform used.
3. Provide sanitized logs and minimal reproduction steps.
4. Run the unit tests and confirm that they pass.
5. Never expose access tokens in issues or commits.

---

**ModelHub Navigator** — Browse repositories, select files, and download model or dataset artifacts through one interactive CLI.
