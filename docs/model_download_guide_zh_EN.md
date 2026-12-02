# ModelScope and Hugging Face Model/Dataset Download Guide and CLI Downloader

> **Supported environments:** Linux, Windows 11 PowerShell, and macOS; Python 3.10+.  
> **Last updated:** 2026-12-02.  
> This guide covers both the traditional `modelscope` SDK and the newer `modelscope-hub` client, and introduces the unified interactive downloader `cli_download.py`.

## Table of Contents

1. [Understand the Three Directory Concepts](#1-understand-the-three-directory-concepts)
2. [Install Python Packages](#2-install-python-packages)
3. [ModelScope Downloads and Storage Directories](#3-modelscope-downloads-and-storage-directories)
4. [Configure Hugging Face Mirrors in China](#4-configure-hugging-face-mirrors-in-china)
5. [Hugging Face Downloads and Storage Directories](#5-hugging-face-downloads-and-storage-directories)
6. [Overview of Download Methods on Both Platforms](#6-overview-of-download-methods-on-both-platforms)
7. [Browse Repository Files and Download Selected Content](#7-browse-repository-files-and-download-selected-content)
8. [Interactive CLI Downloader](#8-interactive-cli-downloader)
9. [Authentication, Permissions, Resuming, and Troubleshooting](#9-authentication-permissions-resuming-and-troubleshooting)
10. [Official Documentation and Mirror References](#10-official-documentation-and-mirror-references)

---

## 1. Understand the Three Directory Concepts

When downloading models, `cache_dir`, `local_dir`, and repository file selection are often confused. They solve different problems.

| Concept | What it controls | Typical configuration |
|---|---|---|
| Cache Directory | Where the downloader stores repository snapshots, version metadata, and cached objects | ModelScope: `MODELSCOPE_CACHE`; HF: `HF_HOME`, `HF_HUB_CACHE` |
| Local Directory | Where the files of a specific repository are placed | Python: `local_dir=`; CLI: `--local-dir` |
| File Selection | Which files in the repository are downloaded | `allow_patterns`, `ignore_patterns`, `--include`, `--exclude`, or explicit file paths |

**Recommendation:** If you need to give ComfyUI, Diffusers, Wan, FLUX, or another project an explicit model path, prefer `local_dir`. Set cache environment variables when you want to manage SDK caches centrally. Do not mistake the cache root for the final directory of an individual model.

For example:

```text
/workspace/
├── cache/
│   ├── modelscope/
│   └── huggingface/
├── models/
│   ├── Qwen3-0.6B/
│   ├── FLUX.1-dev/
│   └── Wan2.1/
└── datasets/
    └── my-dataset/
```

---

## 2. Install Python Packages

### 2.1 ModelScope: Traditional SDK and New Hub Client

Distinguish between these ModelScope-related packages:

| Package | Main purpose | Typical import |
|---|---|---|
| `modelscope` | Model pipelines, traditional SDK, dataset and framework capabilities | `from modelscope import snapshot_download` |
| `modelscope-hub` | Connects to ModelScope Hub for repository browsing, file downloads, and cache management | `from modelscope_hub import HubApi` |

Install the traditional SDK:

```bash
python -m pip install -U modelscope
```

Install the newer Hub client:

```bash
python -m pip install -U modelscope-hub
```

Verify the installations:

```bash
python -c "import modelscope; print(modelscope.__version__)"
python -c "from modelscope_hub import HubApi; print('ModelScope Hub OK')"
```

`modelscope-hub` is a separate package. Its release notes indicate that it and the traditional SDK may both declare command-line entry points such as `modelscope` or `ms`. Therefore, do not blindly overwrite an existing ModelScope framework environment. This guide's CLI uses Python APIs and does not depend on the `modelscope` or `ms` command-line entry points. If you need to maintain a full training/inference environment as well as a downloader, using a separate Conda environment for the downloader is recommended.

### 2.2 Hugging Face Hub

The basic dependency for downloading Hugging Face repositories is:

```bash
python -m pip install -U huggingface_hub
```

The package provides:

- `hf_hub_download()`: download an individual file.
- `snapshot_download()`: download an entire repository or filter files by patterns.
- `HfApi`: query repositories, file lists, revisions, and other metadata.
- `hf`: the official command-line tool.

Verify the installation:

```bash
python -c "import huggingface_hub; print(huggingface_hub.__version__)"
hf --help
```

Install other commonly used packages as needed by your workflow:

```bash
python -m pip install -U transformers datasets diffusers accelerate safetensors
```

| Package | Purpose |
|---|---|
| `transformers` | Load LLMs, vision-language models, text encoders, and more |
| `datasets` | Load, cache, and process Hugging Face datasets |
| `diffusers` | Diffusion models such as Stable Diffusion and FLUX |
| `accelerate` | Helpers for multi-device execution, mixed precision, and distributed loading |
| `safetensors` | Read and write safe tensor weight files |
| `hf_xet` | Xet data-transfer component used by newer Hub download paths; install/use it according to your installed version and its prompts |

### 2.3 Create a Dedicated Environment for the Downloader

```bash
conda create -n model-downloader python=3.11 -y
conda activate model-downloader
python -m pip install -U pip
python -m pip install -U huggingface_hub "modelscope-hub>=0.7.2"
```

This environment does not need PyTorch, ROCm, Transformers, or Diffusers. If you run model inference, install the dependencies required by the corresponding inference environment separately.

---

## 3. ModelScope Downloads and Storage Directories

### 3.1 Default Cache Directories

Common default cache locations for the traditional `modelscope` SDK:

```text
Linux/macOS: ~/.cache/modelscope/hub/
Windows:     C:\Users\<username>\.cache\modelscope\hub\
```

The default cache root for the newer `modelscope-hub` client is:

```text
~/.cache/modelscope/
```

The internal layouts of the newer Hub client and the traditional SDK may differ. Do not rely on a fixed deep cache subdirectory after upgrading the client. If you need a predictable model path, use `local_dir` and keep the value returned by the download function.

### 3.2 Temporarily Set a Model's Local Directory in Python: `local_dir`

Download a model with the traditional SDK:

```python
from modelscope import snapshot_download

model_dir = snapshot_download(
    model_id="Qwen/Qwen3-0.6B",
    local_dir="/workspace/models/Qwen3-0.6B",
)
print("Model directory:", model_dir)
```

Download a dataset snapshot:

```python
from modelscope import dataset_snapshot_download

dataset_dir = dataset_snapshot_download(
    dataset_id="AI-ModelScope/Chinese-Text-Classification",
    local_dir="/workspace/datasets/Chinese-Text-Classification",
)
print("Dataset directory:", dataset_dir)
```

`local_dir` is the preferred parameter when you want repository files written directly to a specified destination.

### 3.3 Temporarily Set the Cache Root in Python: `cache_dir`

```python
from modelscope import snapshot_download

model_dir = snapshot_download(
    model_id="Qwen/Qwen3-0.6B",
    cache_dir="/workspace/cache/modelscope",
)
print(model_dir)
```

`cache_dir` specifies the cache root; it is not equivalent to the `local_dir` of a specific repository. In the traditional SDK, when both `local_dir` and `cache_dir` are provided, `local_dir` takes precedence.

### 3.4 Temporarily Set the Environment Variable: `MODELSCOPE_CACHE`

Apply it to a single command:

```bash
MODELSCOPE_CACHE=/workspace/cache/modelscope python download_model.py
```

Apply it to the current Shell session:

```bash
export MODELSCOPE_CACHE=/workspace/cache/modelscope
python download_model.py
```

When setting it in Python, do so as early as possible, before importing ModelScope modules:

```python
import os
os.environ["MODELSCOPE_CACHE"] = "/workspace/cache/modelscope"

from modelscope import snapshot_download
model_dir = snapshot_download("Qwen/Qwen3-0.6B")
print(model_dir)
```

### 3.5 Permanently Set the ModelScope Cache Directory

Linux Bash:

```bash
echo 'export MODELSCOPE_CACHE=/workspace/cache/modelscope' >> ~/.bashrc
source ~/.bashrc
```

Linux Zsh:

```bash
echo 'export MODELSCOPE_CACHE=/workspace/cache/modelscope' >> ~/.zshrc
source ~/.zshrc
```

Windows PowerShell (permanent for the current user):

```powershell
[System.Environment]::SetEnvironmentVariable(
    "MODELSCOPE_CACHE",
    "D:\AI\cache\modelscope",
    "User"
)
```

Close and reopen PowerShell, then check:

```powershell
$env:MODELSCOPE_CACHE
```

You can also set it only for the current PowerShell window:

```powershell
$env:MODELSCOPE_CACHE = "D:\AI\cache\modelscope"
```

### 3.6 Specify the Destination with the ModelScope CLI

Traditional `modelscope` CLI:

```bash
# Download a model
modelscope download --model Qwen/Qwen3-0.6B \
  --local_dir /workspace/models/Qwen3-0.6B

# Download a dataset
modelscope download --dataset AI-ModelScope/Chinese-Text-Classification \
  --local_dir /workspace/datasets/Chinese-Text-Classification

# Download only specified files
modelscope download --model Qwen/Qwen3-0.6B config.json tokenizer.json

# Filter with include/exclude patterns
modelscope download --model Qwen/Qwen3-0.6B \
  --include '*.safetensors' '*.json' \
  --exclude '*.bin' \
  --local_dir /workspace/models/Qwen3-0.6B
```

Newer `modelscope-hub` CLI:

```bash
# Download an entire model repository
ms-hub download Qwen/Qwen3-0.6B \
  --local-dir /workspace/models/Qwen3-0.6B

# Download a dataset
ms-hub download AI-ModelScope/Chinese-Text-Classification \
  --repo-type dataset \
  --local-dir /workspace/datasets/Chinese-Text-Classification

# Download specified files or patterns only
ms-hub download Qwen/Qwen3-0.6B config.json tokenizer.json
ms-hub download Qwen/Qwen3-0.6B \
  --include '*.safetensors' '*.json' \
  --exclude '*.bin' '*.gguf' \
  --local-dir /workspace/models/Qwen3-0.6B
```

---

## 4. Configure Hugging Face Mirrors in China

### 4.1 Official Site and Common Mirrors

The official Hugging Face Hub website is:

```text
https://huggingface.co
```

Common alternative endpoints used for access from China include:

| Name | Endpoint | Notes |
|---|---|---|
| Official site | `https://huggingface.co` | Official source; permissions and repository status are determined by the official service |
| HF-Mirror | `https://hf-mirror.com` | A commonly used public mirror in China |
| HF-Mirror.net | `https://hf-mirror.net` | Another third-party mirror service |
| Custom endpoint | An HTTPS address supplied by the user | For institutional mirrors or self-hosted proxies |

**Security notice:** These third-party mirrors are not official Hugging Face services. Their synchronization status, repository coverage, availability, and privacy policies may change. For private repositories, gated repositories, and organization-internal repositories, prefer the official endpoint. Do not send a high-privilege access token to a third-party service without evaluating its trustworthiness.

### 4.2 Temporarily Select a Mirror on Linux

Apply it to a single command:

```bash
HF_ENDPOINT=https://hf-mirror.com python download_hf.py
```

Apply it to the current Shell session:

```bash
export HF_ENDPOINT=https://hf-mirror.com
python download_hf.py
```

Switch back to the official site:

```bash
export HF_ENDPOINT=https://huggingface.co
```

### 4.3 Temporarily Select a Mirror in Windows PowerShell

```powershell
$env:HF_ENDPOINT = "https://hf-mirror.com"
python .\download_hf.py
```

Switch to another mirror:

```powershell
$env:HF_ENDPOINT = "https://hf-mirror.net"
```

Restore the official endpoint:

```powershell
$env:HF_ENDPOINT = "https://huggingface.co"
```

### 4.4 Temporarily Select a Mirror in Python

Set the environment variable before importing `huggingface_hub`, because the library reads its environment configuration during import:

```python
import os
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

from huggingface_hub import snapshot_download

model_dir = snapshot_download(
    repo_id="Qwen/Qwen3-0.6B",
    local_dir="/workspace/models/Qwen3-0.6B",
)
print(model_dir)
```

You can also specify `endpoint` explicitly when using the API, avoiding reliance on a global endpoint variable:

```python
from huggingface_hub import HfApi

api = HfApi(endpoint="https://hf-mirror.com")
files = api.list_repo_files("Qwen/Qwen3-0.6B", repo_type="model")
print(files)
```

### 4.5 Permanently Set a Hugging Face Mirror

Linux Bash:

```bash
echo 'export HF_ENDPOINT=https://hf-mirror.com' >> ~/.bashrc
source ~/.bashrc
```

Linux Zsh:

```bash
echo 'export HF_ENDPOINT=https://hf-mirror.com' >> ~/.zshrc
source ~/.zshrc
```

Windows PowerShell (permanent for the current user):

```powershell
[System.Environment]::SetEnvironmentVariable(
    "HF_ENDPOINT",
    "https://hf-mirror.com",
    "User"
)
```

Reopen the terminal and verify:

```powershell
$env:HF_ENDPOINT
```

For a particular task, you can still temporarily override the endpoint using `$env:HF_ENDPOINT` in the current Shell.

### 4.6 Mirror Connection Problems

The HF-Mirror usage guide suggests `HF_HUB_DISABLE_XET=1` as a troubleshooting measure for some `xet-read-token`-related errors:

```bash
HF_HUB_DISABLE_XET=1 HF_ENDPOINT=https://hf-mirror.com \
  hf download Qwen/Qwen3-0.6B --local-dir ./Qwen3-0.6B
```

This is not a universal fix for all network problems. For 401/403 errors, first verify repository access permissions and your token. For 404 errors, check whether the mirror has synchronized the target file. For timeouts, check your network connection and the mirror's status.

---

## 5. Hugging Face Downloads and Storage Directories

### 5.1 Default Cache Directory and Related Environment Variables

The default Hugging Face Hub cache root is usually:

```text
Linux/macOS: ~/.cache/huggingface/
Windows:     C:\Users\<username>\.cache\huggingface\
```

Common environment variables:

| Variable | Purpose | Default / relationship |
|---|---|---|
| `HF_HOME` | Root directory for Hugging Face local data, including tokens and several caches | Defaults to `~/.cache/huggingface` |
| `HF_HUB_CACHE` | Repository cache for Hub models, datasets, Spaces, and related content | Defaults to `$HF_HOME/hub` |
| `HF_XET_CACHE` | Cache for Xet-related data | Defaults to `$HF_HOME/xet` |
| `HF_ASSETS_CACHE` | Cache for assets generated by downstream libraries | Defaults to `$HF_HOME/assets` |
| `HF_TOKEN` | Access token | Overrides the locally stored token |
| `HF_ENDPOINT` | Hub API/download endpoint | Official endpoint or selected mirror |
| `HF_DATASETS_CACHE` | Cache for processed datasets used by the `datasets` library | Used by `datasets`; not the same as the raw Hub repository cache |

`HF_HOME` and `HF_HUB_CACHE` are not the same level of directory. If you only want to move the repository cache, prefer `HF_HUB_CACHE`. If you want to move tokens and multiple Hugging Face caches together, set `HF_HOME`.

### 5.2 Specify the Destination for an Individual File in Python

Use `hf_hub_download()`:

```python
from huggingface_hub import hf_hub_download

file_path = hf_hub_download(
    repo_id="Qwen/Qwen3-0.6B",
    filename="config.json",
    repo_type="model",
    local_dir="/workspace/models/Qwen3-0.6B",
)
print(file_path)
```

For a file in a dataset repository:

```python
file_path = hf_hub_download(
    repo_id="Salesforce/wikitext",
    filename="README.md",
    repo_type="dataset",
    local_dir="/workspace/datasets/wikitext",
)
```

### 5.3 Specify a Local Directory for an Entire Repository in Python

Use `snapshot_download()`:

```python
from huggingface_hub import snapshot_download

model_dir = snapshot_download(
    repo_id="Qwen/Qwen3-0.6B",
    repo_type="model",
    local_dir="/workspace/models/Qwen3-0.6B",
)
print(model_dir)
```

Download all files in a dataset repository:

```python
dataset_dir = snapshot_download(
    repo_id="Salesforce/wikitext",
    repo_type="dataset",
    local_dir="/workspace/datasets/wikitext",
)
print(dataset_dir)
```

### 5.4 Specify the Cache Directory in Python: `cache_dir`

```python
from huggingface_hub import snapshot_download

model_dir = snapshot_download(
    repo_id="Qwen/Qwen3-0.6B",
    repo_type="model",
    cache_dir="/workspace/cache/huggingface/hub",
)
print(model_dir)
```

The difference:

- `cache_dir`: returns a snapshot path managed by the Hub cache system.
- `local_dir`: places repository files in the target folder while preserving their relative paths. This is usually more convenient when a project needs to reference the files directly.

When using `local_dir`, the downloader creates a `.cache/huggingface/` metadata directory under the target directory. It uses this metadata to check file changes and avoid unnecessary downloads. Do not casually delete this metadata directory if you still need incremental updates.

### 5.5 Temporarily Set Cache Directories with Environment Variables

Linux, for a single command:

```bash
HF_HOME=/workspace/cache/huggingface \
HF_HUB_CACHE=/workspace/cache/huggingface/hub \
python download_hf.py
```

Current Shell session:

```bash
export HF_HOME=/workspace/cache/huggingface
export HF_HUB_CACHE=/workspace/cache/huggingface/hub
python download_hf.py
```

Windows PowerShell:

```powershell
$env:HF_HOME = "D:\AI\cache\huggingface"
$env:HF_HUB_CACHE = "D:\AI\cache\huggingface\hub"
python .\download_hf.py
```

Python:

```python
import os
os.environ["HF_HOME"] = "/workspace/cache/huggingface"
os.environ["HF_HUB_CACHE"] = "/workspace/cache/huggingface/hub"

from huggingface_hub import snapshot_download
```

As above, set the environment variables before importing Hugging Face Hub.

### 5.6 Permanently Set Hugging Face Cache Directories

Linux Bash:

```bash
cat >> ~/.bashrc <<'EOF'
export HF_HOME=/workspace/cache/huggingface
export HF_HUB_CACHE=/workspace/cache/huggingface/hub
export HF_HOME=/workspace/cache/huggingface
export HF_HUB_CACHE=/workspace/cache/huggingface/hub
EOF
source ~/.bashrc
```

Windows PowerShell:

```powershell
[System.Environment]::SetEnvironmentVariable(
    "HF_HOME",
    "D:\AI\cache\huggingface",
    "User"
)
[System.Environment]::SetEnvironmentVariable(
    "HF_HUB_CACHE",
    "D:\AI\cache\huggingface\hub",
    "User"
)
```

Reopen the terminal and check:

```powershell
$env:HF_HOME
$env:HF_HUB_CACHE
```

The old variable `HUGGINGFACE_HUB_CACHE` has been replaced by `HF_HUB_CACHE`. New projects should use the new name.

### 5.7 Specify the Destination with the Hugging Face CLI

Download an entire model:

```bash
hf download Qwen/Qwen3-0.6B \
  --local-dir /workspace/models/Qwen3-0.6B
```

Download specified files:

```bash
hf download Qwen/Qwen3-0.6B config.json tokenizer.json \
  --local-dir /workspace/models/Qwen3-0.6B
```

Download a dataset repository:

```bash
hf download Salesforce/wikitext \
  --repo-type dataset \
  --local-dir /workspace/datasets/wikitext
```

Use include/exclude patterns:

```bash
hf download Qwen/Qwen3-0.6B \
  --include '*.safetensors' '*.json' \
  --exclude '*.bin' '*.gguf' \
  --local-dir /workspace/models/Qwen3-0.6B
```

Download a specific revision:

```bash
hf download Qwen/Qwen3-0.6B \
  --revision main \
  --local-dir /workspace/models/Qwen3-0.6B
```

If the installed version of `huggingface_hub` supports CLI dry-run, you can use `--dry-run` to preview the files and sizes before downloading.

---

## 6. Overview of Download Methods on Both Platforms

### 6.1 ModelScope Download Methods

| Method | Models / datasets | Suitable for | Example |
|---|---|---|---|
| Manual web download | Both | A small number of files or initial repository inspection | Open the repository's Files page |
| Traditional Python SDK | Both | Python projects and the traditional ModelScope ecosystem | `snapshot_download()` |
| New Hub Python API | Both | Repository browsing, selective downloads, and programmatic batch downloads | `HubApi.list_repo_files()` / `download_repo()` |
| Traditional CLI | Both | Terminal downloads and include/exclude filtering | `modelscope download` |
| New Hub CLI | Both | Lightweight command-line Hub operations | `ms-hub download` |
| Git + Git LFS | Both, depending on repository support | Git version control or incremental synchronization | `git lfs install && git clone ...` |
| Downstream dataset loader | Datasets | Parse dataset structures, splits, and subsets | `MsDataset.load()` |

Traditional SDK example:

```python
from modelscope import snapshot_download

snapshot_download(
    "Qwen/Qwen3-0.6B",
    local_dir="./models/Qwen3-0.6B",
)
```

New Hub API example:

```python
from modelscope_hub import HubApi

api = HubApi()

# List repository files
files = api.list_repo_files("Qwen/Qwen3-0.6B", "model")
for item in files:
    print(item.path)

# Download the entire repository
result = api.download_repo(
    "Qwen/Qwen3-0.6B",
    "model",
    local_dir="./models/Qwen3-0.6B",
)
print(result)

# Download selected files only
api.download_repo(
    "Qwen/Qwen3-0.6B",
    "model",
    local_dir="./models/Qwen3-0.6B-selected",
    allow_patterns=["config.json", "*.safetensors"],
)
```

Git + LFS example (first check the repository's Git clone URL and LFS support):

```bash
git lfs install
git clone https://www.modelscope.cn/Qwen/Qwen3-0.6B.git
```

### 6.2 Hugging Face Download Methods

| Method | Models / datasets | Suitable for | Example |
|---|---|---|---|
| Manual web download | Both | A small number of files; inspect model cards and file sizes | Files and versions |
| `hf_hub_download` | Both | Download an individual file | Specify `filename` |
| `snapshot_download` | Both | Download an entire repository or filter files | `allow_patterns` |
| `HfApi` | Both | Search repositories, list files, and inspect revisions | `list_repo_files()` |
| Official CLI | Both | Terminal downloads, revisions, destinations, and filters | `hf download` |
| Git + Git LFS | Both, when supported by the repository | Git workflows and repository version control | `git clone` |
| `transformers` | Models | Automatically download while loading a model | `from_pretrained()` |
| `diffusers` | Diffusion models | Load Stable Diffusion, FLUX, and other diffusion pipelines | `DiffusionPipeline.from_pretrained()` |
| `datasets` | Datasets | Load, split, and prepare datasets | `load_dataset()` |
| `HfFileSystem` | Both | Browse the Hub as a file system | `HfFileSystem().ls()` |
| Third-party `hfd` | Both, within the mirror tool's supported scope | Multi-connection downloads via aria2 | `hfd.sh` |

Download a single file:

```python
from huggingface_hub import hf_hub_download

path = hf_hub_download(
    repo_id="Qwen/Qwen3-0.6B",
    filename="config.json",
    local_dir="./models/Qwen3-0.6B",
)
print(path)
```

Download an entire repository:

```python
from huggingface_hub import snapshot_download

path = snapshot_download(
    repo_id="Qwen/Qwen3-0.6B",
    repo_type="model",
    local_dir="./models/Qwen3-0.6B",
)
print(path)
```

Download/load with Transformers:

```python
from transformers import AutoTokenizer, AutoModelForCausalLM

model_id = "Qwen/Qwen3-0.6B"
tokenizer = AutoTokenizer.from_pretrained(
    model_id,
    cache_dir="./cache/hf",
)
model = AutoModelForCausalLM.from_pretrained(
    model_id,
    cache_dir="./cache/hf",
)
```

`from_pretrained()` is primarily intended for loading models. It is not equivalent to a general-purpose tool for copying every file in a repository. If you need all repository files in a controlled directory, prefer the Hub download APIs.

Use Datasets:

```python
from datasets import load_dataset

dataset = load_dataset(
    "Salesforce/wikitext",
    "wikitext-2-raw-v1",
    cache_dir="./cache/hf-datasets",
)
print(dataset)
```

`load_dataset()` downloads, parses, and prepares data according to the dataset definition, then creates a processed-dataset cache. It is not necessarily equivalent to downloading every original file in the Hub repository.

Git + LFS:

```bash
git lfs install
git clone https://huggingface.co/Qwen/Qwen3-0.6B
```

`hfd` is a third-party download script often used with aria2 and HF-Mirror. Inspect the script's contents and source before executing it. It is not the official Hugging Face CLI.

---

## 7. Browse Repository Files and Download Selected Content

### 7.1 Browse on the Website

- **ModelScope:** Open a model or dataset detail page, then open its file list / Files section.
- **Hugging Face:** Open the repository and select **Files and versions**.

The website is useful for checking the repository type, model card, license, filenames, and approximate file sizes before downloading.

### 7.2 Browse a Hugging Face Repository with Python

```python
from huggingface_hub import HfApi

api = HfApi()
repo_id = "Qwen/Qwen3-0.6B"

# List file paths
files = api.list_repo_files(repo_id, repo_type="model")
for path in files:
    print(path)

# Retrieve file/directory node information with list_repo_tree
for item in api.list_repo_tree(
    repo_id,
    repo_type="model",
    recursive=True,
):
    print(type(item).__name__, item.path)
```

`list_repo_tree()` supports parameters such as `path_in_repo`, `recursive`, and `expand`. Use `recursive=False` to query direct children of the current directory, or `recursive=True` to inspect the tree recursively.

### 7.3 Browse a ModelScope Repository with Python

Using the newer ModelScope Hub client:

```python
from modelscope_hub import HubApi

api = HubApi()
files = api.list_repo_files("Qwen/Qwen3-0.6B", "model")

for item in files:
    print(item.path)
    # Depending on the client version, file metadata may also include item.size.
```

For a dataset repository:

```python
files = api.list_repo_files(
    "AI-ModelScope/Chinese-Text-Classification",
    "dataset",
)
for item in files:
    print(item.path)
```

### 7.4 Filter Files from the Command Line

ModelScope:

```bash
modelscope download --model Qwen/Qwen3-0.6B \
  --include '*.json' '*.safetensors' \
  --exclude '*.bin' \
  --local_dir ./selected-model
```

Hugging Face:

```bash
hf download Qwen/Qwen3-0.6B \
  --include '*.json' '*.safetensors' \
  --exclude '*.bin' \
  --local-dir ./selected-model
```

### 7.5 File Selection Strategies

| Requirement | Recommended method | Example |
|---|---|---|
| Download configuration files only | Explicit file paths | `config.json tokenizer.json` |
| Download weights only | Glob | `*.safetensors` |
| Download one subdirectory | Directory prefix/path | `transformer/` |
| Download multiple file types | Multiple Include patterns | `*.json, *.safetensors` |
| Exclude large weights or unwanted formats | Exclude | `*.bin, *.gguf` |
| Pin a model version | Revision | `main`, a tag, or a full commit SHA |
| Display only part of a directory tree | UI display depth | `depth=2`; does not affect the actual file list |

**Important:** Directory-tree display depth and download filtering are separate concepts. For example, setting the display depth to 2 only reduces the amount of output on screen; all files remain in the downloader's file index. To download a deeply nested directory, use its directory number (if it is visible), enter its repository-relative path manually, or use Glob patterns.

---

## 8. Interactive CLI Downloader

### 8.1 Features

`cli_download.py` provides a unified entry point for downloading repositories from ModelScope and Hugging Face. Its main features include:

- Supports both ModelScope and Hugging Face.
- Supports model repositories and dataset repositories.
- Accepts full URLs, `owner/repo`, `hf:owner/repo`, `ms:owner/repo`, and other supported forms.
- Automatically identifies the platform and common repository types from platform URLs. If only `owner/repo` is provided, it asks the user to select a platform.
- Displays a repository directory tree with configurable display depth; `0` means unlimited depth.
- Supports downloading an entire repository, selecting files/folders by their displayed numbers, entering paths manually, and filtering with Glob patterns.
- Supports the official Hugging Face endpoint, built-in mirrors, and user-defined HTTPS endpoints.
- Supports revision, destination directory, and the number of parallel download workers.
- Allows multiple download tasks from different platforms and repositories to be queued in one run, then reviewed and executed together.
- Exits when the user enters `q`, `quit`, or `exit`, or presses `Ctrl+C`.
- Prints a complete configuration summary before downloading to help prevent unintended downloads or writes to the wrong directory.

### 8.2 Finite State Machine

The program uses an event-driven finite state machine (FSM). User actions are converted into events, and events trigger state transitions. This avoids putting every operation into one input loop without clear phase boundaries.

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
    REPO_INPUT --> MENU: CANCEL
    PROVIDER --> MENU: CANCEL
    REPO_TYPE --> MENU: CANCEL
    LISTING --> MENU: CANCEL
    DEPTH --> MENU: CANCEL
    SELECTION --> MENU: CANCEL
    CONFIG --> MENU: CANCEL
    TASK_REVIEW --> MENU: CANCEL
    QUEUE_REVIEW --> MENU: CANCEL
    MENU --> [*]: QUIT
    DOWNLOADING --> [*]: QUIT / CTRL+C
```

Main states:

| State | Responsibility |
|---|---|
| `MENU` | Add tasks, view the queue, start downloads, or exit |
| `REPO_INPUT` | Receive a repository URL or repository ID |
| `PROVIDER` | Ask the user to choose ModelScope or Hugging Face when the platform cannot be determined |
| `REPO_TYPE` | Select a model or dataset repository |
| `LISTING` | Connect to the platform and retrieve the complete file list |
| `DEPTH` | Set the directory-tree display depth |
| `SELECTION` | Choose all files, numbered items, paths, or Glob patterns |
| `CONFIG` | Select revision, destination directory, mirror, and parallel workers |
| `TASK_REVIEW` | Print the current task summary and add it to the pending queue |
| `QUEUE_REVIEW` | Summarize all pending tasks and request confirmation |
| `DOWNLOADING` | Download tasks sequentially from the queue |
| `EXIT` | Exit the program |

### 8.3 Install and Run

Change to the downloader directory:

```bash
cd model_download_cli
```

Install dependencies:

```bash
python -m pip install -U huggingface_hub "modelscope-hub>=0.7.2"
```

Start the interactive program:

```bash
python cli_download.py
```

You can also provide a repository URL in advance:

```bash
python cli_download.py --repo https://huggingface.co/Qwen/Qwen3-0.6B
```

### 8.4 Supported Repository Address Formats

```text
# Full Hugging Face model repository URL
https://huggingface.co/Qwen/Qwen3-0.6B

# Full Hugging Face dataset repository URL
https://huggingface.co/datasets/Salesforce/wikitext

# Full ModelScope model repository URL
https://modelscope.cn/models/Qwen/Qwen3-0.6B

# Full ModelScope dataset repository URL
https://modelscope.cn/datasets/AI-ModelScope/Chinese-Text-Classification

# Hugging Face shorthand
hf:Qwen/Qwen3-0.6B
hf Qwen/Qwen3-0.6B

# ModelScope shorthand
ms:Qwen/Qwen3-0.6B
ms Qwen/Qwen3-0.6B

# Without a platform prefix: the program asks you to select a platform
Qwen/Qwen3-0.6B
```

For an input such as `owner/repo`, the platform cannot be uniquely determined, so the program does not guess. It proceeds to the platform-selection step. Paths such as `/datasets/` in a full URL are used to infer the repository type.

### 8.5 Interactive Selection Example

```text
Select an operation:
  1. Add a model/dataset repository task
  2. View the download queue
  3. Start downloading all pending tasks
  4. Exit

Enter the full repository URL or repository ID:
> https://huggingface.co/Qwen/Qwen3-0.6B

Hugging Face download endpoint:
  0. Official Hugging Face site
  1. HF-Mirror
  2. HF-Mirror.net (third-party mirror)

Directory-tree display depth (0 = unlimited; default = 3)
> 2

Select download content:
  1. Download every file in the repository
  2. Select files/folders by directory-tree number
  3. Enter file or folder paths manually
  4. Filter files with Glob patterns
```

Selecting a directory number recursively selects all files under that directory. If a deeply nested directory is collapsed because of the display-depth limit, enter its full repository-relative path in manual path mode.

### 8.6 Multi-Repository Queue

One program process can add multiple repositories, for example:

1. A Qwen model hosted on ModelScope;
2. A FLUX model hosted on Hugging Face;
3. A dataset hosted on ModelScope;
4. A Wan workflow or related model-file repository hosted on Hugging Face.

After adding tasks, return to the main menu and select **View the download queue** to review them. Then start all queued downloads together. A failed task does not automatically remove other pending tasks. The program marks the failed task and prompts you to inspect it and retry.

### 8.7 Command-Line Arguments

```bash
python cli_download.py --help
```

| Argument | Description | Example |
|---|---|---|
| `--repo` | Pre-fill a repository URL; interactive file selection still follows | `--repo hf:Qwen/Qwen3-0.6B` |
| `--provider` | Specify the platform | `--provider huggingface` |
| `--type` | Specify model or dataset | `--type dataset` |
| `--revision` | Branch, tag, or commit | `--revision main` |
| `--output` | Local destination directory | `--output /workspace/models/Qwen` |
| `--depth` | Directory-tree display depth; `0` means unlimited | `--depth 2` |
| `--mirror` | `official`, `1`, `2`, or a custom HTTPS endpoint | `--mirror 1` |
| `--workers` | Number of parallel download workers; maximum 32 | `--workers 8` |
| `--yes` | Skip final download-queue confirmation; file selection remains interactive | `--yes` |

Example:

```bash
python cli_download.py \
  --repo https://huggingface.co/datasets/Salesforce/wikitext \
  --provider huggingface \
  --type dataset \
  --revision main \
  --output /workspace/datasets/wikitext \
  --depth 2 \
  --mirror 1 \
  --workers 8
```

### 8.8 Configuration Review Before Download

The program prints the following information before downloading:

- Platform name;
- Repository ID;
- Repository type;
- Revision;
- Whether the entire repository or selected files will be downloaded;
- Number of files planned for download;
- Final destination directory;
- Whether a mirror is enabled and its URL;
- Number of parallel download workers;
- The selected file list for partial downloads.

A download starts only after the task has been added to the queue and the user confirms the queue at the review step.

---

## 9. Authentication, Permissions, Resuming, and Troubleshooting

### 9.1 Hugging Face Token

Some private repositories and gated repositories require you to request access on the Hugging Face website and configure an access token first.

Linux:

```bash
export HF_TOKEN="hf_xxxxxxxxxxxxxxxxx"
python cli_download.py
```

Windows PowerShell:

```powershell
$env:HF_TOKEN = "hf_xxxxxxxxxxxxxxxxx"
python .\cli_download.py
```

Do not put tokens in public repositories, README files, shell history, or screenshots. Before sending a token through a third-party mirror, verify that the service is trustworthy and supports the required authentication method.

### 9.2 ModelScope Token

For private ModelScope repositories or operations that require authentication, configure:

```bash
export MODELSCOPE_API_TOKEN="your_modelscope_token"
python cli_download.py
```

Windows PowerShell:

```powershell
$env:MODELSCOPE_API_TOKEN = "your_modelscope_token"
```

### 9.3 Resuming Interrupted Downloads

The download implementations in Hugging Face Hub and the newer ModelScope Hub client support cache reuse and related resume mechanisms. After an interruption, it is recommended that you:

1. Do not delete files that have already been downloaded into the destination directory.
2. Rerun the download with the same repository, revision, and local directory.
3. If using HF `local_dir`, preserve the `.cache/huggingface/` metadata directory inside it.
4. Check that sufficient disk space is available.

Resume behavior may differ across transfer backends, mirror sites, and file types. The fact that a task can be rerun does not mean every third-party mirror guarantees seamless, lossless resumption.

### 9.4 401 / 403 Errors

Possible causes:

- The repository is private.
- You have not been granted access to the gated repository.
- The token is missing, expired, or lacks sufficient permissions.
- The third-party mirror does not support the repository's authentication method.

Troubleshooting order: first confirm on the official website that your account can access the repository, then configure a valid token. For private or gated repositories, prefer switching to the official endpoint.

### 9.5 404 Errors

Possible causes:

- The repository ID is misspelled.
- The wrong repository type (`model` or `dataset`) was selected.
- The specified revision does not exist.
- The third-party mirror has not synchronized the target repository or file.

### 9.6 Download Completed, but the Model Fails to Load

The downloader is responsible for downloading files; it does not determine whether a model is compatible with your inference framework. Also verify:

- Whether the directory structure and weight files required by the model card are complete;
- The architecture name in the model configuration;
- The versions of Transformers, Diffusers, ComfyUI, and custom nodes;
- ROCm, PyTorch, and Python version compatibility;
- Weight precision, quantization format, and VRAM requirements;
- Whether the dataset repository requires additional scripts, extraction, or data-preparation steps.

---

## 10. Official Documentation and Mirror References

### ModelScope

- [ModelScope Official Website](https://modelscope.cn/)
- [Traditional ModelScope CLI Documentation](https://github.com/modelscope/modelscope/blob/master/docs/source/command.md)
- [ModelScope Hub Official Python SDK / CLI Repository](https://github.com/modelscope/modelscope_hub)
- [ModelScope Model Download Guide](https://modelscope.cn/docs/models/download)
- [ModelScope Dataset Download Guide](https://modelscope.cn/docs/datasets/download)

### Hugging Face

- [Hugging Face Hub Download Guide](https://huggingface.co/docs/huggingface_hub/guides/download)
- [Hugging Face Hub CLI Guide](https://huggingface.co/docs/huggingface_hub/guides/cli)
- [Hugging Face Hub Environment Variables](https://huggingface.co/docs/huggingface_hub/package_reference/environment_variables)
- [Hugging Face HfApi Reference](https://huggingface.co/docs/huggingface_hub/package_reference/hf_api)
- [Hugging Face Official Website](https://huggingface.co/)

### Mirrors

- [HF-Mirror](https://hf-mirror.com/)
- [HF-Mirror.net Quick Start Guide](https://hf-mirror.net/en/docs/quick-start)

---

## Appendix: `requirements.txt`

```text
huggingface_hub>=1.0.0
modelscope-hub>=0.7.2
```

> This CLI uses `HubApi` from `modelscope-hub` and `HfApi` / `snapshot_download` from `huggingface_hub`. The traditional `modelscope` package is an optional compatibility/model-loading component and is not a required dependency of this CLI.

### 8.9 Unit Tests and Current Limitations

Run the following command from the downloader directory:

```bash
python -m unittest discover -s tests -v
```

The tests cover repository URL/shorthand parsing, directory-tree depth trimming, recursive directory selection, Glob selection, file-list normalization, and valid/invalid state-machine transitions. The tests do not access real remote repositories and do not demonstrate that actual network downloads have been tested successfully with your account or instance.

The current version focuses on **model and dataset repositories** on ModelScope and Hugging Face. Hugging Face Spaces are not supported for now. The public ModelScope Hub file-list API is primarily exposed through `list_repo_files(repo_id, repo_type)`. Some client versions may not support listing files at a specific revision. If this limitation is detected, the program warns that the file tree may have been generated from the default branch, while the actual download still uses the selected revision. If you need files added or renamed in a non-default revision, inspect that revision's file list first to avoid selecting files based only on the default-branch tree.
