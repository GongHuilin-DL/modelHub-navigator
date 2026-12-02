# ModelHub Navigator

**面向 ModelScope 与 Hugging Face 的交互式模型/数据集仓库下载器**

ModelHub Navigator 是一个基于 Python 的命令行工具，用于浏览 ModelScope 和 Hugging Face 上的模型、数据集仓库，并按需下载整个仓库或指定文件。它将仓库识别、文件树浏览、文件筛选、下载参数配置和多任务队列整合到一个交互式流程中。

项目的目标是让用户不必记忆两套平台的下载 API 和命令参数，也能完成跨平台仓库浏览与选择性下载。

> **项目定位**：本 README 介绍 ModelHub Navigator 软件本身。关于 ModelScope / Hugging Face 的 SDK、官方 CLI、缓存目录、镜像和平台下载机制，请阅读独立的下载指南：
> - [ModelScope 与 Hugging Face 下载指南（简体中文）](docs/model_download_guide_zh_CN.md)
> - [ModelScope and Hugging Face Download Guide (English)](docs/model_download_guide_zh_EN.md)

---

## 目录

- [功能概览](#功能概览)
- [运行环境](#运行环境)
- [快速开始](#快速开始)
- [使用流程](#使用流程)
- [仓库地址格式](#仓库地址格式)
- [下载范围选择](#下载范围选择)
- [命令行参数](#命令行参数)
- [配置与认证](#配置与认证)
- [项目结构](#项目结构)
- [内部设计](#内部设计)
- [运行测试](#运行测试)
- [常见问题](#常见问题)
- [当前限制](#当前限制)
- [贡献与反馈](#贡献与反馈)

## 功能概览

| 功能 | 说明 |
|---|---|
| 双平台支持 | 支持 ModelScope 和 Hugging Face |
| 仓库类型 | 支持模型仓库（Model）和数据集仓库（Dataset） |
| 智能识别 | 解析平台 URL、`owner/repo`、`hf:` / `ms:` 等简写 |
| 文件树浏览 | 获取仓库文件清单，以目录树形式展示文件和目录 |
| 显示深度控制 | 限制目录树展示深度；不影响底层完整文件清单和可选文件范围 |
| 灵活选择 | 支持全仓库、目录树编号、仓库内路径和 Glob 模式 |
| 下载参数 | 支持 Revision、本地保存目录、Hugging Face Endpoint 和并行线程数 |
| 多任务队列 | 单次运行中添加多个仓库任务，统一检查并按顺序执行 |
| 任务确认 | 下载前展示平台、仓库、版本、文件数量、目标目录和端点等信息 |
| 交互控制 | 支持返回上一步、取消当前任务以及 `q` / `quit` / `exit` / `Ctrl+C` 退出 |
| SDK 兼容处理 | 对部分 SDK 方法签名进行参数适配，并提供 ModelScope 传统 SDK 回退路径 |

## 运行环境

- Python 3.10 或更高版本
- 网络连接（访问目标仓库所需）
- ModelScope 仓库：`modelscope-hub`；兼容回退路径可能使用传统 `modelscope` SDK
- Hugging Face 仓库：`huggingface_hub`

本项目是下载工具，不负责加载或运行模型。通常不需要安装 PyTorch、Transformers、Diffusers、ROCm 或 CUDA。只有在你自己的后续工作流需要时，才应在对应环境中安装这些框架。

## 快速开始

### 1. 获取项目

```bash
git clone <YOUR_REPOSITORY_URL>
cd modelhub-navigator
```

如果你是通过 ZIP 包获取项目，解压后进入包含 `cli_download.py` 的项目目录即可。

### 2. 创建独立 Python 环境（推荐）

使用 Conda：

```bash
conda create -n modelhub-navigator python=3.11 -y
conda activate modelhub-navigator
```

也可以使用 Python 自带的虚拟环境：

```bash
python -m venv .venv

# Windows PowerShell
.\.venv\Scripts\Activate.ps1

# Linux / macOS
source .venv/bin/activate
```

### 3. 安装依赖

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

`requirements.txt` 当前包含：

```text
huggingface_hub>=1.0.0
modelscope-hub>=0.7.2
```

### 4. 启动程序

```bash
python cli_download.py
```

也可以预先传入一个仓库地址，程序仍会继续执行交互式文件选择和参数确认：

```bash
python cli_download.py --repo https://huggingface.co/Qwen/Qwen3-0.6B
```

查看命令行帮助：

```bash
python cli_download.py --help
```

## 使用流程

程序以交互式向导组织一次下载任务。典型流程如下：

1. 输入仓库 URL 或仓库 ID。
2. 自动识别平台和仓库类型；无法识别时手动选择。
3. 指定 Revision（分支、Tag 或 Commit），或使用平台默认版本。
4. 获取仓库文件列表并生成目录树。
5. 设置目录树显示深度。
6. 选择下载整个仓库，或筛选部分文件。
7. 设置本地保存目录和并行下载线程数。
8. 检查任务摘要并加入下载队列。
9. 继续添加其他仓库，或查看队列。
10. 确认后按队列顺序执行下载。

### 主菜单

程序主菜单提供以下操作：

- **新增模型/数据集仓库任务**：启动任务配置向导。
- **查看下载队列**：查看已添加任务、状态、文件数量和目标目录。
- **开始下载所有待处理任务**：统一确认后开始下载。
- **退出程序**：退出当前会话。

### 目录树深度

目录树深度只控制终端中显示多少层目录，不会删除或截断程序获取的完整文件索引。例如，设置深度为 `2` 时，深层目录可能折叠显示，但仍可通过手动路径或 Glob 规则选择其中的文件。

输入 `0` 表示不限制显示深度。

## 仓库地址格式

程序支持以下输入形式：

| 输入形式 | 示例 | 说明 |
|---|---|---|
| Hugging Face 完整 URL | `https://huggingface.co/Qwen/Qwen3-0.6B` | 自动识别平台和模型类型 |
| Hugging Face 数据集 URL | `https://huggingface.co/datasets/Salesforce/wikitext` | 自动识别数据集类型 |
| ModelScope 完整 URL | `https://modelscope.cn/models/Qwen/Qwen3-0.6B` | 自动识别平台和模型类型 |
| ModelScope 数据集 URL | `https://modelscope.cn/datasets/AI-ModelScope/Chinese-Text-Classification` | 自动识别数据集类型 |
| 平台前缀 | `hf:Qwen/Qwen3-0.6B`、`ms:Qwen/Qwen3-0.6B` | 明确指定平台 |
| 空格前缀 | `hf Qwen/Qwen3-0.6B`、`ms Qwen/Qwen3-0.6B` | 明确指定平台 |
| 仓库 ID | `Qwen/Qwen3-0.6B` | 需要进一步选择平台 |
| HF URI | `hf://datasets/org/repo` | 支持 `hf://` 形式 |

当前工具面向模型和数据集仓库，不支持 Hugging Face Spaces。

## 下载范围选择

获取仓库文件列表后，可以选择以下四种方式：

### 1. 下载整个仓库

下载当前仓库在所选 Revision 下的完整文件快照。

### 2. 通过目录树编号选择

可以输入一个或多个编号，例如：

```text
1,3,8
```

- 选择文件编号：只选择对应文件。
- 选择目录编号：递归选择该目录下的全部文件。

### 3. 手动输入仓库内路径

可以输入文件路径或目录路径，多个路径用逗号分隔：

```text
config.json, tokenizer/, transformer/model.safetensors
```

目录路径会递归匹配其下的所有文件。路径应当是仓库内相对路径。

### 4. 使用 Glob 模式

输入一个或多个 Include 模式，并可选输入 Exclude 模式：

```text
Include: *.safetensors, *.json
Exclude: *.bin, *.gguf
```

程序使用文件路径匹配模式，最终将匹配结果作为本次下载范围。

## 命令行参数

| 参数 | 说明 | 默认值 / 示例 |
|---|---|---|
| `--repo` | 预填仓库 URL 或 `owner/repo`；后续仍进入交互式选择 | `--repo hf:Qwen/Qwen3-0.6B` |
| `--provider` | 指定平台：`modelscope` 或 `huggingface` | `--provider huggingface` |
| `--type` | 指定仓库类型：`model` 或 `dataset` | `--type model` |
| `--revision` | 分支、Tag 或 Commit | `--revision main` |
| `--output` | 本地保存目录 | `--output ./downloads/Qwen3` |
| `--depth` | 文件树最大显示深度；`0` 表示不限制 | `--depth 3` |
| `--mirror` | Hugging Face 端点：`official`、`1`、`2` 或自定义 HTTPS URL | `--mirror official` |
| `--workers` | 并行下载线程数，程序限制为 1–32 | `--workers 8` |
| `--yes` | 跳过最终下载队列确认；不会跳过交互式文件范围选择 | `--yes` |
| `-h`, `--help` | 显示帮助 | `python cli_download.py --help` |

示例：

```bash
# 预填 Hugging Face 仓库地址
python cli_download.py --repo https://huggingface.co/Qwen/Qwen3-0.6B

# 指定平台、仓库类型、版本和目标目录
python cli_download.py \
  --repo Qwen/Qwen3-0.6B \
  --provider huggingface \
  --type model \
  --revision main \
  --output ./downloads/Qwen3 \
  --workers 8

# 使用 Hugging Face 镜像，并跳过最后的队列确认
python cli_download.py \
  --repo hf:Qwen/Qwen3-0.6B \
  --mirror 1 \
  --yes
```

注意：`--yes` 只跳过最终的下载队列确认。仓库选择、文件范围选择等交互步骤仍会执行，因此它不是完全非交互式批处理接口。

## 配置与认证

### Hugging Face

程序读取环境变量 `HF_TOKEN` 作为访问 Token。若下载公开仓库，通常可以不设置 Token；访问私有或受限仓库时，需要提供具有相应权限的 Token。

Windows PowerShell（当前终端会话）：

```powershell
$env:HF_TOKEN = "hf_xxxxxxxxxxxxxxxxx"
python .\cli_download.py
```

Linux / macOS：

```bash
export HF_TOKEN="hf_xxxxxxxxxxxxxxxxx"
python cli_download.py
```

程序提供官方端点、内置第三方镜像以及自定义 HTTPS Endpoint。第三方镜像不属于 Hugging Face 官方服务；使用前请自行评估其可信度、同步状态和认证支持。私有或受限仓库优先考虑官方端点。

### ModelScope

程序读取环境变量 `MODELSCOPE_API_TOKEN` 作为访问 Token，并读取 `MODELSCOPE_ENDPOINT` 作为可选站点配置。未设置 Endpoint 时使用程序默认站点。

Windows PowerShell：

```powershell
$env:MODELSCOPE_API_TOKEN = "your-token"
python .\cli_download.py
```

Linux / macOS：

```bash
export MODELSCOPE_API_TOKEN="your-token"
python cli_download.py
```

### 安全建议

- 不要把 Token 直接写入源代码、README、提交记录或公开日志。
- 不要将含 Token 的终端截图或调试输出公开发布。
- 为 Token 设置完成任务所需的最小权限。
- 不要在不可信的第三方镜像中使用高权限凭据。

## 项目结构

```text
modelhub-navigator/
├── cli_download.py                 # 交互式命令行下载器
├── requirements.txt                # Python 运行依赖
├── README.md                       # English documentation
├── README_zh_CN.md                 # 简体中文项目说明
├── model_download_guide_zh_CN.md   # 中文平台下载指南
├── model_download_guide_zh_EN.md   # English platform download guide
└── tests/
    └── test_cli_download.py        # 单元测试
```

如果你当前使用的发行包尚未包含两份独立下载指南，请从项目文档目录或对应发布版本中获取；README 中的相对链接应与指南文件在同一目录时保持有效。

## 内部设计

### 适配器结构

平台相关的仓库列表和下载操作由适配器封装：

- `ModelScopeAdapter`：优先使用 `modelscope_hub.HubApi`；必要时尝试传统 ModelScope SDK 的兼容路径。
- `HuggingFaceAdapter`：使用 `huggingface_hub.HfApi` 获取仓库文件列表，并通过 `snapshot_download()` 下载文件。

公共数据结构 `RepoFile` 用于统一文件路径和可选文件大小；`DownloadTask` 保存单个任务的平台、仓库类型、Revision、输出目录、端点、文件范围、并行线程数和任务状态。

### 事件驱动有限状态机

交互流程由事件驱动有限状态机（Finite State Machine, FSM）管理。主要状态如下：

| 状态 | 职责 |
|---|---|
| `MENU` | 新增任务、查看队列、开始下载或退出 |
| `REPO_INPUT` | 输入并校验仓库标识 |
| `PROVIDER` | 选择或确认平台 |
| `REPO_TYPE` | 选择模型或数据集仓库 |
| `LISTING` | 获取仓库文件列表 |
| `DEPTH` | 设置目录树显示深度 |
| `SELECTION` | 选择全量或部分文件 |
| `CONFIG` | 设置下载参数 |
| `TASK_REVIEW` | 检查任务摘要并决定是否入队 |
| `QUEUE_REVIEW` | 汇总待下载任务并确认执行 |
| `DOWNLOADING` | 按队列顺序执行下载 |
| `EXIT` | 结束程序 |

非法状态迁移会被拒绝，避免在不符合当前流程的阶段执行事件。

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

## 运行测试

在项目根目录执行：

```bash
python -m unittest discover -s tests -v
```

当前测试覆盖：

- 仓库 URL、平台前缀和简写格式解析；
- Hugging Face Spaces 拒绝逻辑及仓库 ID 校验相关行为；
- 目录树深度显示与完整文件索引分离；
- 目录递归选择和 Glob 文件筛选；
- SDK 文件列表结果归一化；
- ModelScope / Hugging Face 适配器的模拟调用；
- FSM 正常状态流转和非法状态迁移。

测试使用模拟对象，不会实际访问远端仓库，也不代表真实账号、Token、镜像和网络环境下的下载均已验证。

## 常见问题

### 获取文件列表失败

请依次检查：

1. 仓库 URL 或 `owner/repo` 是否正确；
2. 平台和仓库类型是否匹配；
3. 仓库是否公开，或当前 Token 是否具备访问权限；
4. 指定的 Revision 是否存在；
5. 当前网络和所选 Endpoint 是否可用。

### 401 / 403

通常与私有仓库、受限仓库授权、Token 缺失/过期/权限不足或镜像认证能力有关。先在平台官方页面确认账号权限，再检查对应环境变量。

### 404

检查仓库 ID、仓库类型和 Revision。使用镜像时，还需确认镜像是否同步了目标仓库。

### 下载中断

收到 `Ctrl+C` 后程序退出。已完成文件通常会保留；重新执行相同仓库和目标目录时，能否复用已有文件或续传取决于底层 SDK、版本和传输端点。不要将其理解为所有镜像和所有文件都保证无损续传。

### 下载完成但模型无法加载

本工具只负责仓库文件下载，不负责验证模型结构、权重完整性或推理框架兼容性。请进一步核对模型卡、配置文件、权重格式、许可证以及实际运行环境的框架版本。

## 当前限制

- 当前程序是交互式 CLI，不是带持久化配置的后台服务或 GUI。
- 下载队列仅保存在当前 Python 进程内；退出程序后，队列配置不会自动持久化。
- 当前版本按队列顺序逐个执行任务；`--workers` 控制单个仓库下载调用的并行参数，不代表多个仓库任务并行执行。
- `--yes` 只跳过最终队列确认，仓库文件选择仍是交互式的。
- 不支持 Hugging Face Spaces。
- ModelScope 不同 SDK 版本的文件列表 API 对 Revision 的支持可能不同；若列表 API 不支持 Revision，预览目录树可能来自默认分支，而实际下载仍会传入所选 Revision。
- 下载中断后的复用/续传能力取决于底层 SDK、文件类型和服务端点。
- 第三方镜像的可用性、同步延迟、认证支持和服务策略不由本项目控制。

## 贡献与反馈

欢迎通过 Issue 或 Pull Request 提交问题、功能建议和代码改进。提交前建议：

1. 在独立 Python 环境中复现问题；
2. 说明操作系统、Python 版本、依赖版本和使用的平台；
3. 提供脱敏后的错误日志和最小复现步骤；
4. 运行单元测试，确认现有测试通过；
5. 不要在 Issue 或提交内容中公开访问 Token。

---

**ModelHub Navigator** — Browse repositories, select files, and download model or dataset artifacts through one interactive CLI.
