# ModelScope 与 Hugging Face 模型/数据集下载指南及 CLI 下载器

> 适用环境：Linux、Windows 11 PowerShell、macOS；Python 3.10+。  
> 最后整理：2026-12-02。  
> 本文同时介绍传统 `modelscope` SDK 与新版 `modelscope-hub`，并提供统一的交互式下载器 `cli_download.py`。

## 目录

1. [先理解三个目录概念](#1-先理解三个目录概念)
2. [Python 包安装](#2-python-包安装)
3. [ModelScope 下载与保存目录](#3-modelscope-下载与保存目录)
4. [Hugging Face 国内镜像配置](#4-hugging-face-国内镜像配置)
5. [Hugging Face 下载与保存目录](#5-hugging-face-下载与保存目录)
6. [两大平台的下载方式总览](#6-两大平台的下载方式总览)
7. [查看仓库文件与部分下载](#7-查看仓库文件与部分下载)
8. [交互式 CLI 下载器](#8-交互式-cli-下载器)
9. [认证、权限、续传与常见问题](#9-认证权限续传与常见问题)
10. [官方与镜像参考资料](#10-官方与镜像参考资料)

---

## 1. 先理解三个目录概念

模型下载时经常混淆 `cache_dir`、`local_dir` 和仓库内文件筛选。三者解决的是不同问题。

| 概念 | 解决的问题 | 典型配置 |
|---|---|---|
| Cache Directory（缓存根目录） | 下载工具把仓库快照、版本元信息、缓存对象放在哪里 | ModelScope `MODELSCOPE_CACHE`；HF `HF_HOME`、`HF_HUB_CACHE` |
| Local Directory（本地保存目录） | 某一个仓库的文件最终直接放在哪里 | Python `local_dir=`；CLI `--local-dir` |
| File Selection（文件筛选） | 仓库中究竟下载哪些文件 | `allow_patterns`、`ignore_patterns`、`--include`、`--exclude`、指定文件路径 |

**建议：** 需要给 ComfyUI、Diffusers、Wan、FLUX 等项目指定明确的模型路径时，优先使用 `local_dir`。需要统一管理 SDK 缓存时，再设置缓存环境变量。不要把缓存根目录误认为每一个模型的最终目录。

例如：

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

## 2. Python 包安装

### 2.1 ModelScope：传统 SDK 与新版 Hub 客户端

ModelScope 相关包需要区分：

| 包 | 主要用途 | 典型导入 |
|---|---|---|
| `modelscope` | 模型 Pipeline、传统 SDK、数据集等框架能力 | `from modelscope import snapshot_download` |
| `modelscope-hub` | 连接 ModelScope Hub，仓库浏览、文件下载和缓存管理 | `from modelscope_hub import HubApi` |

安装传统 SDK：

```bash
python -m pip install -U modelscope
```

安装新版 Hub 客户端：

```bash
python -m pip install -U modelscope-hub
```

验证：

```bash
python -c "import modelscope; print(modelscope.__version__)"
python -c "from modelscope_hub import HubApi; print('ModelScope Hub OK')"
```

`modelscope-hub` 是独立包。新版客户端发行说明指出，它和传统 SDK 都可能声明 `modelscope`、`ms` 等命令入口，因此在已有 ModelScope 框架的环境中不应盲目覆盖安装。本文 CLI 使用 Python API，不依赖 `modelscope` 或 `ms` 命令入口。若要同时维护完整训练/推理环境和下载工具，推荐将下载器放入独立 conda 环境。

### 2.2 Hugging Face Hub

下载 Hugging Face 仓库最基础的依赖是：

```bash
python -m pip install -U huggingface_hub
```

该包提供：

- `hf_hub_download()`：下载单个文件。
- `snapshot_download()`：下载整个仓库或按模式筛选文件。
- `HfApi`：查询仓库、文件列表、版本等信息。
- `hf`：官方命令行工具。

验证：

```bash
python -c "import huggingface_hub; print(huggingface_hub.__version__)"
hf --help
```

其他常见包按工作流选装：

```bash
python -m pip install -U transformers datasets diffusers accelerate safetensors
```

| 包 | 用途 |
|---|---|
| `transformers` | 加载 LLM、视觉语言模型、文本编码器等 |
| `datasets` | 加载、缓存、处理 Hugging Face 数据集 |
| `diffusers` | Stable Diffusion、FLUX 等 Diffusion 模型 |
| `accelerate` | 多设备、混合精度和分布式加载辅助 |
| `safetensors` | 安全张量权重文件读写 |
| `hf_xet` | 新版 Hub 下载链路中使用的 Xet 数据传输组件，按安装版本/提示使用 |

### 2.3 推荐为下载工具建立独立环境

```bash
conda create -n model-downloader python=3.11 -y
conda activate model-downloader
python -m pip install -U pip
python -m pip install -U huggingface_hub "modelscope-hub>=0.7.2"
```

该环境不需要安装 PyTorch、ROCm、Transformers 或 Diffusers。若运行模型推理，则仍应在对应的推理环境中安装其所需依赖。

---

## 3. ModelScope 下载与保存目录

### 3.1 默认缓存目录

传统 `modelscope` SDK 常见默认缓存位置：

```text
Linux/macOS: ~/.cache/modelscope/hub/
Windows:     C:\Users\<用户名>\.cache\modelscope\hub\
```

新版 `modelscope-hub` 的缓存根目录默认是：

```text
~/.cache/modelscope/
```

新版 Hub 和传统 SDK 的内部布局可能不同，升级客户端后不要依赖某个固定的深层缓存子目录。需要明确模型路径时，应使用 `local_dir` 并保存下载函数返回值。

### 3.2 Python 临时指定单个模型的本地目录：`local_dir`

传统 SDK 下载模型：

```python
from modelscope import snapshot_download

model_dir = snapshot_download(
    model_id="Qwen/Qwen3-0.6B",
    local_dir="/workspace/models/Qwen3-0.6B",
)
print("模型目录：", model_dir)
```

下载数据集快照：

```python
from modelscope import dataset_snapshot_download

dataset_dir = dataset_snapshot_download(
    dataset_id="AI-ModelScope/Chinese-Text-Classification",
    local_dir="/workspace/datasets/Chinese-Text-Classification",
)
print("数据集目录：", dataset_dir)
```

`local_dir` 是指定仓库文件直接落盘位置的首选参数。

### 3.3 Python 临时指定缓存根目录：`cache_dir`

```python
from modelscope import snapshot_download

model_dir = snapshot_download(
    model_id="Qwen/Qwen3-0.6B",
    cache_dir="/workspace/cache/modelscope",
)
print(model_dir)
```

`cache_dir` 是缓存根目录，不等价于某个仓库的 `local_dir`。传统 SDK 中同时提供 `local_dir` 和 `cache_dir` 时，`local_dir` 优先。

### 3.4 临时环境变量：`MODELSCOPE_CACHE`

单条命令临时生效：

```bash
MODELSCOPE_CACHE=/workspace/cache/modelscope python download_model.py
```

当前 Shell 会话内生效：

```bash
export MODELSCOPE_CACHE=/workspace/cache/modelscope
python download_model.py
```

在 Python 代码中设置时，必须尽量早于 ModelScope 相关模块的导入：

```python
import os
os.environ["MODELSCOPE_CACHE"] = "/workspace/cache/modelscope"

from modelscope import snapshot_download
model_dir = snapshot_download("Qwen/Qwen3-0.6B")
print(model_dir)
```

### 3.5 永久指定 ModelScope 缓存目录

Linux Bash：

```bash
echo 'export MODELSCOPE_CACHE=/workspace/cache/modelscope' >> ~/.bashrc
source ~/.bashrc
```

Linux Zsh：

```bash
echo 'export MODELSCOPE_CACHE=/workspace/cache/modelscope' >> ~/.zshrc
source ~/.zshrc
```

Windows PowerShell（当前用户永久生效）：

```powershell
[System.Environment]::SetEnvironmentVariable(
    "MODELSCOPE_CACHE",
    "D:\AI\cache\modelscope",
    "User"
)
```

关闭并重新打开 PowerShell 后检查：

```powershell
$env:MODELSCOPE_CACHE
```

也可仅在当前 PowerShell 窗口临时设置：

```powershell
$env:MODELSCOPE_CACHE = "D:\AI\cache\modelscope"
```

### 3.6 ModelScope CLI 指定保存目录

传统 `modelscope` CLI：

```bash
# 下载模型
modelscope download --model Qwen/Qwen3-0.6B \
  --local_dir /workspace/models/Qwen3-0.6B

# 下载数据集
modelscope download --dataset AI-ModelScope/Chinese-Text-Classification \
  --local_dir /workspace/datasets/Chinese-Text-Classification

# 只下载指定文件
modelscope download --model Qwen/Qwen3-0.6B config.json tokenizer.json

# 使用 include/exclude 过滤
modelscope download --model Qwen/Qwen3-0.6B \
  --include '*.safetensors' '*.json' \
  --exclude '*.bin' \
  --local_dir /workspace/models/Qwen3-0.6B
```

新版 `modelscope-hub` CLI：

```bash
# 下载整个模型仓库
ms-hub download Qwen/Qwen3-0.6B \
  --local-dir /workspace/models/Qwen3-0.6B

# 下载数据集
ms-hub download AI-ModelScope/Chinese-Text-Classification \
  --repo-type dataset \
  --local-dir /workspace/datasets/Chinese-Text-Classification

# 只下载指定文件或模式
ms-hub download Qwen/Qwen3-0.6B config.json tokenizer.json
ms-hub download Qwen/Qwen3-0.6B \
  --include '*.safetensors' '*.json' \
  --exclude '*.bin' '*.gguf' \
  --local-dir /workspace/models/Qwen3-0.6B
```

---

## 4. Hugging Face 国内镜像配置

### 4.1 官方站点与常用镜像

Hugging Face Hub 官方站点：

```text
https://huggingface.co
```

常见的国内访问替代端点：

| 名称 | Endpoint | 说明 |
|---|---|---|
| 官方站 | `https://huggingface.co` | 官方源，访问权限和仓库状态以官方为准 |
| HF-Mirror | `https://hf-mirror.com` | 国内常见公益镜像服务 |
| HF-Mirror.net | `https://hf-mirror.net` | 另一第三方镜像服务 |
| 自定义端点 | 用户提供的 HTTPS 地址 | 适用于机构内部镜像或自建代理 |

**安全提示：** 上述第三方镜像不是 Hugging Face 官方服务，镜像同步状态、可访问范围、服务可用性和隐私策略可能变化。私有仓库、Gated Repo、组织内部仓库优先使用官方端点。不要未经评估就把高权限访问 Token 发给第三方服务。

### 4.2 Linux 临时指定镜像

单条命令生效：

```bash
HF_ENDPOINT=https://hf-mirror.com python download_hf.py
```

当前 Shell 会话生效：

```bash
export HF_ENDPOINT=https://hf-mirror.com
python download_hf.py
```

改回官方站：

```bash
export HF_ENDPOINT=https://huggingface.co
```

### 4.3 Windows PowerShell 临时指定镜像

```powershell
$env:HF_ENDPOINT = "https://hf-mirror.com"
python .\download_hf.py
```

切换到另一个镜像：

```powershell
$env:HF_ENDPOINT = "https://hf-mirror.net"
```

恢复官方端点：

```powershell
$env:HF_ENDPOINT = "https://huggingface.co"
```

### 4.4 Python 代码临时指定镜像

环境变量应当在导入 `huggingface_hub` 之前设置，因为该库在导入时读取其环境变量配置。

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

也可以在使用 API 时显式指定 `endpoint`，避免依赖全局端点变量：

```python
from huggingface_hub import HfApi

api = HfApi(endpoint="https://hf-mirror.com")
files = api.list_repo_files("Qwen/Qwen3-0.6B", repo_type="model")
print(files)
```

### 4.5 永久指定 Hugging Face 镜像

Linux Bash：

```bash
echo 'export HF_ENDPOINT=https://hf-mirror.com' >> ~/.bashrc
source ~/.bashrc
```

Linux Zsh：

```bash
echo 'export HF_ENDPOINT=https://hf-mirror.com' >> ~/.zshrc
source ~/.zshrc
```

Windows PowerShell（当前用户永久生效）：

```powershell
[System.Environment]::SetEnvironmentVariable(
    "HF_ENDPOINT",
    "https://hf-mirror.com",
    "User"
)
```

重新打开终端后验证：

```powershell
$env:HF_ENDPOINT
```

如果某次任务需要使用其他端点，仍可通过当前 Shell 的 `$env:HF_ENDPOINT` 临时覆盖。

### 4.6 镜像访问异常

HF-Mirror 的使用说明提供了 `HF_HUB_DISABLE_XET=1` 作为部分 `xet-read-token` 相关错误的排查方法：

```bash
HF_HUB_DISABLE_XET=1 HF_ENDPOINT=https://hf-mirror.com \
  hf download Qwen/Qwen3-0.6B --local-dir ./Qwen3-0.6B
```

这不是所有网络问题的通用解决方案。若出现 401/403，应先确认仓库访问许可和 Token；若出现 404，应确认镜像是否同步该文件；若出现超时，则先检查网络和镜像状态。

---

## 5. Hugging Face 下载与保存目录

### 5.1 默认缓存目录与相关环境变量

Hugging Face Hub 默认缓存根目录通常是：

```text
Linux/macOS: ~/.cache/huggingface/
Windows:     C:\Users\<用户名>\.cache\huggingface\
```

常用变量：

| 变量 | 用途 | 默认/关系 |
|---|---|---|
| `HF_HOME` | Hugging Face 本地数据根目录，含 Token 和多个缓存 | 默认 `~/.cache/huggingface` |
| `HF_HUB_CACHE` | Hub 模型、数据集、Space 等仓库缓存 | 默认 `$HF_HOME/hub` |
| `HF_XET_CACHE` | Xet 相关缓存 | 默认 `$HF_HOME/xet` |
| `HF_ASSETS_CACHE` | 下游库产生的资产缓存 | 默认 `$HF_HOME/assets` |
| `HF_TOKEN` | 访问 Token | 覆盖本地保存的 Token |
| `HF_ENDPOINT` | Hub API/下载端点 | 官方端点或选定镜像 |
| `HF_DATASETS_CACHE` | `datasets` 库处理后数据集的缓存 | 由 datasets 库使用，不等于 Hub 原始仓库缓存 |

`HF_HOME` 与 `HF_HUB_CACHE` 不是同一个层级。只想把模型仓库缓存放到指定目录，优先设置 `HF_HUB_CACHE`；希望 Token 和多种 Hugging Face 缓存统一迁移，则设置 `HF_HOME`。

### 5.2 Python 指定单个文件的保存目录

使用 `hf_hub_download()`：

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

数据集仓库文件：

```python
file_path = hf_hub_download(
    repo_id="Salesforce/wikitext",
    filename="README.md",
    repo_type="dataset",
    local_dir="/workspace/datasets/wikitext",
)
```

### 5.3 Python 指定整个仓库的本地目录

使用 `snapshot_download()`：

```python
from huggingface_hub import snapshot_download

model_dir = snapshot_download(
    repo_id="Qwen/Qwen3-0.6B",
    repo_type="model",
    local_dir="/workspace/models/Qwen3-0.6B",
)
print(model_dir)
```

下载数据集仓库的全部文件：

```python
dataset_dir = snapshot_download(
    repo_id="Salesforce/wikitext",
    repo_type="dataset",
    local_dir="/workspace/datasets/wikitext",
)
print(dataset_dir)
```

### 5.4 Python 指定缓存目录：`cache_dir`

```python
from huggingface_hub import snapshot_download

model_dir = snapshot_download(
    repo_id="Qwen/Qwen3-0.6B",
    repo_type="model",
    cache_dir="/workspace/cache/huggingface/hub",
)
print(model_dir)
```

区别：

- `cache_dir`：返回的是 Hub 缓存系统管理的快照路径。
- `local_dir`：把仓库文件按原始相对目录结构放进目标文件夹，更适合项目直接引用。

使用 `local_dir` 时，下载器会在目标目录下创建 `.cache/huggingface/` 元数据目录，用于检查文件变化并避免重复下载。不要在尚需增量更新时随意删除该元数据目录。

### 5.5 临时环境变量指定缓存目录

Linux：

```bash
HF_HOME=/workspace/cache/huggingface \
HF_HUB_CACHE=/workspace/cache/huggingface/hub \
python download_hf.py
```

当前 Shell 会话：

```bash
export HF_HOME=/workspace/cache/huggingface
export HF_HUB_CACHE=/workspace/cache/huggingface/hub
python download_hf.py
```

Windows PowerShell：

```powershell
$env:HF_HOME = "D:\AI\cache\huggingface"
$env:HF_HUB_CACHE = "D:\AI\cache\huggingface\hub"
python .\download_hf.py
```

Python 代码：

```python
import os
os.environ["HF_HOME"] = "/workspace/cache/huggingface"
os.environ["HF_HUB_CACHE"] = "/workspace/cache/huggingface/hub"

from huggingface_hub import snapshot_download
```

同样应先设置环境变量，再导入 Hugging Face Hub。

### 5.6 永久指定 Hugging Face 缓存目录

Linux Bash：

```bash
cat >> ~/.bashrc <<'EOF'
export HF_HOME=/workspace/cache/huggingface
export HF_HUB_CACHE=/workspace/cache/huggingface/hub
EOF
source ~/.bashrc
```

Windows PowerShell：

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

重新打开终端后检查：

```powershell
$env:HF_HOME
$env:HF_HUB_CACHE
```

旧变量 `HUGGINGFACE_HUB_CACHE` 已被 `HF_HUB_CACHE` 替代，建议新项目使用新名称。

### 5.7 Hugging Face CLI 指定保存目录

下载整个模型：

```bash
hf download Qwen/Qwen3-0.6B \
  --local-dir /workspace/models/Qwen3-0.6B
```

下载指定文件：

```bash
hf download Qwen/Qwen3-0.6B config.json tokenizer.json \
  --local-dir /workspace/models/Qwen3-0.6B
```

下载数据集仓库：

```bash
hf download Salesforce/wikitext \
  --repo-type dataset \
  --local-dir /workspace/datasets/wikitext
```

使用 include/exclude：

```bash
hf download Qwen/Qwen3-0.6B \
  --include '*.safetensors' '*.json' \
  --exclude '*.bin' '*.gguf' \
  --local-dir /workspace/models/Qwen3-0.6B
```

下载特定 revision：

```bash
hf download Qwen/Qwen3-0.6B \
  --revision main \
  --local-dir /workspace/models/Qwen3-0.6B
```

若当前安装的 `huggingface_hub` 版本支持 CLI dry-run，可先用 `--dry-run` 预览将下载的文件及大小，再正式执行。

---

## 6. 两大平台的下载方式总览

### 6.1 ModelScope 下载方式

| 方式 | 模型/数据集 | 适用情形 | 示例 |
|---|---|---|---|
| 网页手动下载 | 两者 | 只需少量文件、想先查看仓库 | 打开仓库 Files 页面 |
| 传统 Python SDK | 两者 | Python 项目、传统 ModelScope 生态 | `snapshot_download()` |
| 新版 Hub Python API | 两者 | 仓库浏览、选择性下载、程序化批量下载 | `HubApi.list_repo_files()` / `download_repo()` |
| 传统 CLI | 两者 | 终端下载、include/exclude | `modelscope download` |
| 新版 Hub CLI | 两者 | 轻量命令行 Hub 操作 | `ms-hub download` |
| Git + Git LFS | 两者（取决于仓库支持情况） | 需要 Git 版本管理或增量同步 | `git lfs install && git clone ...` |
| 下游数据加载器 | 数据集 | 需要解析数据集结构、split、subset | `MsDataset.load()` |

传统 SDK 示例：

```python
from modelscope import snapshot_download

snapshot_download(
    "Qwen/Qwen3-0.6B",
    local_dir="./models/Qwen3-0.6B",
)
```

新版 Hub API 示例：

```python
from modelscope_hub import HubApi

api = HubApi()

# 查看仓库的文件列表
files = api.list_repo_files("Qwen/Qwen3-0.6B", "model")
for item in files:
    print(item.path)

# 下载整个仓库
result = api.download_repo(
    "Qwen/Qwen3-0.6B",
    "model",
    local_dir="./models/Qwen3-0.6B",
)
print(result)

# 只下载某些文件
api.download_repo(
    "Qwen/Qwen3-0.6B",
    "model",
    local_dir="./models/Qwen3-0.6B-selected",
    allow_patterns=["config.json", "*.safetensors"],
)
```

Git + LFS 示例（先检查仓库 Git 克隆地址和 LFS 支持情况）：

```bash
git lfs install
git clone https://www.modelscope.cn/Qwen/Qwen3-0.6B.git
```

### 6.2 Hugging Face 下载方式

| 方式 | 模型/数据集 | 适用情形 | 示例 |
|---|---|---|---|
| 网页手动下载 | 两者 | 少量文件、查看模型卡和文件大小 | Files and versions |
| `hf_hub_download` | 两者 | 单文件下载 | 指定 `filename` |
| `snapshot_download` | 两者 | 整个仓库或文件过滤 | `allow_patterns` |
| `HfApi` | 两者 | 检索仓库、列文件和版本 | `list_repo_files()` |
| 官方 CLI | 两者 | 终端下载、指定 revision、目录和过滤 | `hf download` |
| Git + Git LFS | 两者（仓库支持时） | Git 工作流、仓库版本控制 | `git clone` |
| `transformers` | 模型 | 加载模型时自动下载 | `from_pretrained()` |
| `diffusers` | Diffusion 模型 | 加载 Stable Diffusion、FLUX 等 | `DiffusionPipeline.from_pretrained()` |
| `datasets` | 数据集 | 加载、拆分和准备数据集 | `load_dataset()` |
| `HfFileSystem` | 两者 | 把 Hub 当作文件系统浏览 | `HfFileSystem().ls()` |
| 第三方 `hfd` | 两者（镜像工具支持范围内） | 借助 aria2 多连接下载 | `hfd.sh` |

单文件：

```python
from huggingface_hub import hf_hub_download

path = hf_hub_download(
    repo_id="Qwen/Qwen3-0.6B",
    filename="config.json",
    local_dir="./models/Qwen3-0.6B",
)
print(path)
```

完整仓库：

```python
from huggingface_hub import snapshot_download

path = snapshot_download(
    repo_id="Qwen/Qwen3-0.6B",
    repo_type="model",
    local_dir="./models/Qwen3-0.6B",
)
print(path)
```

使用 Transformers 下载/加载：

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

`from_pretrained()` 主要面向加载模型，不等价于通用仓库文件复制工具。若需要将完整仓库文件下载到可控目录，优先使用 Hub 的下载 API。

使用 Datasets：

```python
from datasets import load_dataset

dataset = load_dataset(
    "Salesforce/wikitext",
    "wikitext-2-raw-v1",
    cache_dir="./cache/hf-datasets",
)
print(dataset)
```

`load_dataset()` 会根据数据集定义执行下载、解析和准备，生成处理后的数据集缓存；它不一定等价于下载 Hub 仓库中的全部原始文件。

Git + LFS：

```bash
git lfs install
git clone https://huggingface.co/Qwen/Qwen3-0.6B
```

`hfd` 是第三方下载脚本，常与 aria2 和 HF-Mirror 配合使用。应先检查脚本内容和来源，再执行下载；它不是 Hugging Face 官方 CLI。

---

## 7. 查看仓库文件与部分下载

### 7.1 在网页查看

- ModelScope：进入模型或数据集详情页，打开文件列表/Files 区域。
- Hugging Face：进入仓库，打开 **Files and versions**。

网页适合先确认仓库类型、模型卡、许可证、文件名和大致文件体积。

### 7.2 通过 Python 查看 Hugging Face 仓库

```python
from huggingface_hub import HfApi

api = HfApi()
repo_id = "Qwen/Qwen3-0.6B"

# 文件路径列表
files = api.list_repo_files(repo_id, repo_type="model")
for path in files:
    print(path)

# 如果要取得文件/目录节点信息，可使用 list_repo_tree
for item in api.list_repo_tree(
    repo_id,
    repo_type="model",
    recursive=True,
):
    print(type(item).__name__, item.path)
```

`list_repo_tree()` 支持 `path_in_repo`、`recursive`、`expand` 等参数；`recursive=False` 可以查询当前目录的直接子节点，`recursive=True` 可以递归查看。

### 7.3 通过 Python 查看 ModelScope 仓库

新版 ModelScope Hub：

```python
from modelscope_hub import HubApi

api = HubApi()
files = api.list_repo_files("Qwen/Qwen3-0.6B", "model")

for item in files:
    print(item.path)
    # 部分版本的文件元信息还可能包含 item.size 等字段
```

对于数据集仓库：

```python
files = api.list_repo_files(
    "AI-ModelScope/Chinese-Text-Classification",
    "dataset",
)
for item in files:
    print(item.path)
```

### 7.4 通过命令行进行文件筛选

ModelScope：

```bash
modelscope download --model Qwen/Qwen3-0.6B \
  --include '*.json' '*.safetensors' \
  --exclude '*.bin' \
  --local_dir ./selected-model
```

Hugging Face：

```bash
hf download Qwen/Qwen3-0.6B \
  --include '*.json' '*.safetensors' \
  --exclude '*.bin' \
  --local-dir ./selected-model
```

### 7.5 文件选择策略

| 需求 | 建议方法 | 示例 |
|---|---|---|
| 只下载配置文件 | 精确文件路径 | `config.json tokenizer.json` |
| 只下载权重 | Glob | `*.safetensors` |
| 只下载某个子目录 | 目录前缀/路径 | `transformer/` |
| 下载多个文件类型 | 多个 Include | `*.json, *.safetensors` |
| 排除大权重或不需要的格式 | Exclude | `*.bin, *.gguf` |
| 固定模型版本 | Revision | `main`、Tag 或完整 Commit SHA |
| 只看目录树的一部分 | UI 显示深度 | `depth=2`，不影响真实文件列表 |

**重要：** 目录树显示深度和下载筛选是两件事。比如把显示深度设为 2，只是减少屏幕输出；实际文件仍然全部保留在下载器的文件索引中。需要下载深层目录时，可以使用目录编号（若该目录在显示范围内）、直接输入目录相对路径，或者使用 Glob 模式。

---

## 8. 交互式 CLI 下载器

### 8.1 功能设计

`cli_download.py` 提供统一的 ModelScope / Hugging Face 仓库下载入口，主要功能如下：

- 支持 ModelScope、Hugging Face 两个平台。
- 支持模型仓库和数据集仓库。
- 支持完整网址、`owner/repo`、`hf:owner/repo`、`ms:owner/repo` 等写法。
- 能从平台 URL 自动识别平台和常见仓库类型；仅有 `owner/repo` 时会让用户选择平台。
- 显示仓库目录树，可设置显示深度；`0` 表示不限制。
- 支持下载整个仓库、通过编号选择文件/文件夹、手动输入路径、Glob 筛选。
- 支持 Hugging Face 官方端点、内置镜像和用户自定义 HTTPS endpoint。
- 支持 revision、保存目录和下载并行线程数。
- 一次运行中可以建立多个不同平台、不同仓库的下载任务，并统一确认和执行。
- 用户输入 `q`、`quit`、`exit` 或按 `Ctrl+C` 时退出。
- 正式下载前打印完整配置摘要，减少误下载和误写目录。

### 8.2 状态机

程序采用事件触发的有限状态机（FSM）。用户操作转换为事件，事件触发状态迁移，而不是把全部操作堆在一个没有阶段约束的输入循环中。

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

主要状态：

| 状态 | 职责 |
|---|---|
| `MENU` | 新增任务、查看队列、开始下载、退出 |
| `REPO_INPUT` | 接收仓库网址或仓库 ID |
| `PROVIDER` | 无法判断平台时询问 ModelScope / Hugging Face |
| `REPO_TYPE` | 选择模型或数据集仓库 |
| `LISTING` | 连接平台并读取完整文件列表 |
| `DEPTH` | 设置目录树显示深度 |
| `SELECTION` | 选择全量、编号、路径或 Glob |
| `CONFIG` | 选择 revision、保存目录、镜像、并行线程 |
| `TASK_REVIEW` | 打印当前任务摘要并加入待下载队列 |
| `QUEUE_REVIEW` | 汇总所有待下载任务并要求确认 |
| `DOWNLOADING` | 按队列顺序逐个下载 |
| `EXIT` | 退出程序 |

### 8.3 安装和运行

进入下载器目录：

```bash
cd model_download_cli
```

安装依赖：

```bash
python -m pip install -U huggingface_hub "modelscope-hub>=0.7.2"
```

启动交互式程序：

```bash
python cli_download.py
```

也可以预先传入仓库 URL：

```bash
python cli_download.py --repo https://huggingface.co/Qwen/Qwen3-0.6B
```

### 8.4 仓库地址写法

```text
# 完整 Hugging Face 模型仓库地址
https://huggingface.co/Qwen/Qwen3-0.6B

# 完整 Hugging Face 数据集仓库地址
https://huggingface.co/datasets/Salesforce/wikitext

# 完整 ModelScope 模型仓库地址
https://modelscope.cn/models/Qwen/Qwen3-0.6B

# 完整 ModelScope 数据集仓库地址
https://modelscope.cn/datasets/AI-ModelScope/Chinese-Text-Classification

# Hugging Face 简写
hf:Qwen/Qwen3-0.6B
hf Qwen/Qwen3-0.6B

# ModelScope 简写
ms:Qwen/Qwen3-0.6B
ms Qwen/Qwen3-0.6B

# 不带平台前缀：程序会询问平台
Qwen/Qwen3-0.6B
```

对于 `owner/repo` 这种无法唯一判断平台的输入，程序不会凭空猜测，而是进入平台选择步骤。完整 URL 中的 `/datasets/` 等路径会用于推断仓库类型。

### 8.5 交互选择示例

```text
请选择操作：
  1. 新增模型/数据集仓库任务
  2. 查看下载队列
  3. 开始下载所有待处理任务
  4. 退出程序

请输入仓库完整网址或仓库 ID：
> https://huggingface.co/Qwen/Qwen3-0.6B

Hugging Face 下载端点：
  0. Hugging Face 官方站
  1. HF-Mirror
  2. HF-Mirror.net（第三方镜像）

目录树显示深度（0 表示不限制；默认 3）
> 2

下载内容选择方式：
  1. 下载整个仓库的全部文件
  2. 根据目录树编号选择文件/文件夹
  3. 手动输入文件路径或文件夹路径
  4. 使用 Glob 通配符筛选文件
```

选择目录编号会递归选择该目录中的所有文件；若某个深层目录因显示深度限制而折叠，可以在手动路径模式输入完整的仓库内相对路径。

### 8.6 多仓库队列

一个程序进程可以连续添加不同仓库，例如：

1. ModelScope 上的 Qwen 模型；
2. Hugging Face 上的 FLUX 模型；
3. ModelScope 上的数据集；
4. Hugging Face 上的 Wan 工作流或相关模型文件仓库。

添加后回到主菜单，选择“查看下载队列”确认任务，然后统一开始下载。某个任务失败不会自动删除其他待执行任务；程序会标记失败状态，提示检查后重试。

### 8.7 命令行参数

```bash
python cli_download.py --help
```

| 参数 | 说明 | 示例 |
|---|---|---|
| `--repo` | 预填仓库地址，仍进入交互式文件选择 | `--repo hf:Qwen/Qwen3-0.6B` |
| `--provider` | 指定平台 | `--provider huggingface` |
| `--type` | 指定模型或数据集 | `--type dataset` |
| `--revision` | 分支、Tag 或 Commit | `--revision main` |
| `--output` | 本地保存目录 | `--output /workspace/models/Qwen` |
| `--depth` | 目录树显示深度，0 不限制 | `--depth 2` |
| `--mirror` | `official`、`1`、`2` 或自定义 HTTPS endpoint | `--mirror 1` |
| `--workers` | 并行下载线程数，最大 32 | `--workers 8` |
| `--yes` | 跳过最终下载队列确认；文件选择仍然交互 | `--yes` |

示例：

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

### 8.8 正式下载前的配置确认

程序会打印：

- 平台名称；
- 仓库 ID；
- 仓库类型；
- revision；
- 下载整个仓库还是指定文件；
- 计划下载文件数量；
- 最终保存目录；
- 是否使用镜像，以及镜像 URL；
- 并行下载线程数；
- 部分下载时展示选中文件列表。

只有将任务加入队列，并在队列确认步骤选择开始下载后，才会执行下载。

---

## 9. 认证、权限、续传与常见问题

### 9.1 Hugging Face Token

部分私有仓库或 Gated Repo 需要先在 Hugging Face 官方页面申请访问权限，并配置访问 Token。

Linux：

```bash
export HF_TOKEN="hf_xxxxxxxxxxxxxxxxx"
python cli_download.py
```

Windows PowerShell：

```powershell
$env:HF_TOKEN = "hf_xxxxxxxxxxxxxxxxx"
python .\cli_download.py
```

不要把 Token 写入公开代码仓库、README、命令历史或截图。通过第三方镜像传递 Token 前，应先确认服务可信且支持对应认证方式。

### 9.2 ModelScope Token

ModelScope 私有仓库或需要认证的操作可配置：

```bash
export MODELSCOPE_API_TOKEN="your_modelscope_token"
python cli_download.py
```

Windows PowerShell：

```powershell
$env:MODELSCOPE_API_TOKEN = "your_modelscope_token"
```

### 9.3 断点续传

Hugging Face Hub 和新版 ModelScope Hub 客户端的下载实现都支持缓存复用/续传相关机制。中断后建议：

1. 不要先删除保存目录中的已下载文件；
2. 使用相同仓库、revision 和本地目录重新执行；
3. 若使用 HF `local_dir`，保留目录中的 `.cache/huggingface/` 元数据；
4. 检查磁盘是否有足够空间。

不同传输层、镜像站和文件类型的续传能力可能不同，不能将“可重复执行”理解为每个第三方镜像都保证无损断点续传。

### 9.4 401 / 403

可能原因：

- 仓库是私有仓库；
- Gated Repo 尚未获得授权；
- Token 缺失、过期或权限不足；
- 第三方镜像不支持该仓库的授权方式。

排查顺序：先在官方网页确认当前账号有权访问，再设置正确 Token；私有或 Gated 仓库优先切换官方 endpoint。

### 9.5 404

可能原因：

- 仓库 ID 拼写错误；
- `model` 与 `dataset` 类型选错；
- 指定的 revision 不存在；
- 第三方镜像尚未同步目标仓库或文件。

### 9.6 下载完成但模型加载失败

下载器负责下载文件，不会替你判断模型与推理框架兼容性。还需要核对：

- 模型卡给出的目录结构和权重文件是否齐全；
- 模型配置文件中的架构名称；
- Transformers / Diffusers / ComfyUI / 自定义节点版本；
- ROCm、PyTorch、Python 版本兼容性；
- 权重精度、量化格式、显存需求；
- 数据集仓库是否还需要额外脚本、解压或数据准备步骤。

---

## 10. 官方与镜像参考资料

### ModelScope

- [ModelScope 官方网站](https://modelscope.cn/)
- [ModelScope 传统 CLI 使用文档](https://github.com/modelscope/modelscope/blob/master/docs/source/command.md)
- [ModelScope Hub 官方 Python SDK / CLI 仓库](https://github.com/modelscope/modelscope_hub)
- [ModelScope 模型下载说明](https://modelscope.cn/docs/models/download)
- [ModelScope 数据集下载说明](https://modelscope.cn/docs/datasets/download)

### Hugging Face

- [Hugging Face Hub 下载文件指南](https://huggingface.co/docs/huggingface_hub/guides/download)
- [Hugging Face Hub CLI 指南](https://huggingface.co/docs/huggingface_hub/guides/cli)
- [Hugging Face Hub 环境变量](https://huggingface.co/docs/huggingface_hub/package_reference/environment_variables)
- [Hugging Face HfApi 参考](https://huggingface.co/docs/huggingface_hub/package_reference/hf_api)
- [Hugging Face 官方仓库](https://huggingface.co/)

### 镜像

- [HF-Mirror](https://hf-mirror.com/)
- [HF-Mirror.net 使用说明](https://hf-mirror.net/en/docs/quick-start)

---

## 附：requirements.txt

```text
huggingface_hub>=1.0.0
modelscope-hub>=0.7.2
```

> 本文 CLI 使用 `modelscope-hub` 的 `HubApi`，以及 `huggingface_hub` 的 `HfApi` / `snapshot_download`。传统 `modelscope` 包是可选的兼容/模型加载组件，不是该 CLI 的必需依赖。

### 8.9 单元测试与当前边界

在下载器目录执行：

```bash
python -m unittest discover -s tests -v
```

测试覆盖仓库 URL/简写解析、目录树深度裁剪、目录递归选择、Glob 选择、文件列表归一化和状态机合法/非法迁移。测试不访问真实远端仓库，也不代表实际网络下载已在你的账号和实例上实测成功。

当前版本聚焦 ModelScope / Hugging Face 的 **模型和数据集仓库**，暂不支持 Hugging Face Spaces。ModelScope 当前 Hub 文件列表 API 的公开接口以 `list_repo_files(repo_id, repo_type)` 为主，部分客户端版本可能不支持按 revision 列出文件；程序会在检测到该情况时提醒：文件树可能按默认分支生成，而正式下载仍使用所选 revision。若你要下载非默认 revision 中新增或改名的文件，建议先检查该版本的文件清单，避免仅按默认分支文件树进行选择。
