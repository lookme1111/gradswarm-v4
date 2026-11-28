# gradswarm —— 双轨毕业设计 + 论文 Swarm 平台

给一个题目方向与材料，同一份 `project.json` 同时驱动两条轨：

- **设计轨**：产出真能跑的工程代码与实验日志；
- **论文轨**：只读 `project.json`，把真实产物写成论文，每个数字、每张图都能指回一条运行日志。

**没有 API key 也能跑**：默认 `mock` 模式离线运行，0 元，不联网、不读密钥；跑通看到成品后，再按第 4 节接免费大模型。

> **mock 模式的边界（务必先看）**：mock 不调用任何大模型，`builder` 生成的是一份**通用数据流水线参考实现**（合成数据 → 基线/回归 → 误差评估 → JSON 指标），够用来验证"事实源 → 闸门 → 论文溯源"整条链路，但它**不会**针对你的专业生成领域专用工程（例如 RTL 代码、硬件描述）。要得到贴合题目的工程代码，必须走 live 模式（第 4 节），由模型按 `design.architecture` 生成。


## 目录与产物结构

```
.
├── config/
│   ├── models.yaml              # 模型分档（mock / gemini_free / groq_free / ollama / openai_any）
│   └── topics/                  # 题目配置（可插拔，换题目只改这里）
│       └── demo_airq.yaml
├── schemas/
│   ├── project.schema.json       # project.json 的 JSON Schema
│   └── examples/project.example.json
├── gradswarm/
│   ├── cli.py                    # 命令行入口
│   ├── core/                    # 事实源、存储、路由、闸门、编排
│   ├── agents/
│   │   ├── design/               # scope survey architect builder runner
│   │   └── thesis/               # writer reviewer defender
│   ├── exec/                     # 子进程 / 容器沙箱
│   ├── render/                   # markdown / latex / docx / charts
│   └── verify/                   # 引用核验 / 数字溯源
├── templates/
│   ├── thesis/generic/           # 论文模板（换学校复制本目录）
│   └── citations/               # 引用格式（gbt7714 / apa）
├── webapp/                       # Python 后端（REST + SSE 日志流 + 静态服务）
├── frontend/                     # React 前端源码（镜像内编译为 dist）
├── Dockerfile                    # 多阶段镜像构建
├── docker-compose.yml            # 一键启动：docker compose up
└── runs/
    └── <run_id>/
        ├── project.json          # 唯一事实源（需求/选型/接口/指标/实验/日志）
        ├── logs/                 # 各阶段运行日志 events.jsonl
        ├── data/                 # 演示用合成数据
        ├── thesis/               # 分章草稿 md
        └── artifacts/
            ├── code/             # builder 生成的可执行代码
            ├── figures/          # 脚本生成的图表 PNG
            └── thesis/           # 论文 md / tex / docx / pdf
```

## 1. 60 秒跑通（Docker 一键启动，0 元，不需要任何 API key）

前提：本机装好 [Docker Desktop](https://www.docker.com/products/docker-desktop/)（或 Docker Engine + Compose）。

```bash
# 1) 构建镜像并启动（首次自动拉取依赖、编译前端）
docker compose up -d --build

# 2) 打开浏览器访问图形界面
#    http://localhost:8765
```

打开后：侧边栏「**选题向导**」选方向（网页 / 集成电路 / 其他）→ 分步确定课题、类型、美观程度 / 协议、架构、优化部件 → 生成题目并运行全流程。也可以在「**模型配置**」页接入你的大模型 API（不接就一直用离线 mock）。

常用命令：

```bash
docker compose up -d        # 启动（已构建过时无需 --build）
docker compose down         # 停止
docker compose logs -f      # 查看后端日志
```

运行成果（论文 docx / 工程代码 / 测试截图 / `project.json`）全部持久化到宿主机 `./runs/`。

### 本地开发（不用 Docker，直接跑 Python）

```bash
python3 -m pip install -r requirements.txt
python3 -m gradswarm doctor
python3 -m gradswarm init --topic config/topics/demo_airq.yaml --run-dir runs/demo --mode mock
python3 -m gradswarm all --run-dir runs/demo --mock

# 图形界面（默认端口 8765）
python3 webapp/server.py --port 8765
```

前端二次开发：`cd frontend && npm install && npm run dev`（端口 3015，自动代理后端）。

### 真实产物树（`runs/demo/`）

```
runs/demo/
├── project.json                         # 唯一事实源
├── data/
│   └── synthetic_series.csv              # 演示合成数据（标注 synthetic）
├── logs/
│   ├── events.jsonl                     # 全阶段执行记录
│   ├── scope.log  survey.log  architect.log
│   ├── builder.log  runner.log  RUN1.log
│   └── writer.log  reviewer.log  defender.log
├── thesis/
│   ├── chapter1.md  chapter2.md  chapter3.md   # 分章草稿
├── artifacts/
│   ├── code/
│   │   ├── demo_airq_pipeline.py        # 可执行工程代码
│   │   └── README.md
│   ├── figures/
│   │   ├── metrics_target_vs_actual.png
│   │   └── run_duration.png
│   └── thesis/
│       ├── thesis.md                    # 论文 Markdown（草稿，不是交稿件）
│       ├── thesis.tex                   # LaTeX 源码
│       ├── thesis.docx                   # Word 稿（可交稿）
│       ├── thesis.pdf                    # PDF 稿（可交稿，xelatex 编译）
│       ├── thesis.aux  thesis.out  thesis.log   # 编译中间文件
```

**可交稿文件**：`artifacts/thesis/thesis.docx` 与 `artifacts/thesis/thesis.pdf`；`thesis.md` 是草稿，不交。

查看当前进度与计数：

```bash
python3 -m gradswarm status --run-dir runs/demo
python3 -m gradswarm status --run-dir runs/demo --json
```

## 2. 换成你自己的题目

题目、学校模板、引用格式全部是配置，代码不绑定任何专业。

```bash
# 1) 复制演示题目文件，改名
cp config/topics/demo_airq.yaml config/topics/my_topic.yaml

# 2) 用编辑器打开 my_topic.yaml，逐项填写：
#    title / title_en / major / keywords / background / problem / objectives / constraints
#    data_sources 里写明数据来源；真实数据未接入前保留 todo 条目

# 3) 用新题目初始化
python3 -m gradswarm init --topic config/topics/my_topic.yaml --run-dir runs/my_topic --mode mock

# 4) 跑全流程
python3 -m gradswarm all --run-dir runs/my_topic --mock
```

换学校模板：复制 `templates/thesis/generic/` 为 `templates/thesis/<学校名>/`，改其中的 `template.yaml` 与 `thesis.tex.j2`，然后在题目 yaml 里把 `school_template` 改成 `<学校名>`。

换引用格式：在题目 yaml 里把 `citation_style` 改成 `gbt7714` 或 `apa`，对应 `templates/citations/<style>.yaml`。

## 3. 接免费大模型（可选；不接就一直用 mock）

mock 模式不联网、不读 key。要让模型写正文，三选一，先把值填进仓库根目录的 `.env`：

```bash
cp .env.example .env
```

### 方案 A：Gemini 免费层（主力：写论文正文、做架构）

```ini
GEMINI_API_KEY=你的key
GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
GEMINI_MODEL=gemini-2.0-flash
```

### 方案 B：Groq 免费层（廉价档：检索筛选、打标签）

```ini
GROQ_API_KEY=你的key
GROQ_BASE_URL=https://api.groq.com/openai/v1
GROQ_MODEL=llama-3.1-8b-instant
```

### 方案 C：Ollama 本地兜底（不花钱、断网可用）

先在本机装好 Ollama 并拉取模型，再填：

```ini
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_MODEL=qwen2.5:7b
```

**填好 key 之后**，再启动一次 live 运行（去掉 `--mock`，用 `--profile` 指定模型档）：

```bash
python3 -m gradswarm init --topic config/topics/my_topic.yaml --run-dir runs/my_topic --mode live --profile gemini_free
python3 -m gradswarm all --run-dir runs/my_topic --profile gemini_free
```

任何一步出问题，回退离线模式跑通流程：

```bash
python3 -m gradswarm all --run-dir runs/my_topic --mock
```

## 4. 成本表

| 模式 | 花费 | 用途 |
|---|---|---|
| mock | 0 元 | 本地跑通、看产物结构、调试流程 |
| gemini_free | 0 元（免费额度内） | 写论文正文、做架构设计 |
| groq_free | 0 元（免费额度内） | 检索筛选、打标签等廉价调用 |
| ollama | 0 元 | 本地离线兜底 |
| openai_any | 按端点计费 | 任意 OpenAI 兼容端点（DeepSeek / 通义 / 自建 vLLM） |

## 5. 只跑某一个阶段

| 命令 | 执行阶段 |
|---|---|
| `python3 -m gradswarm plan --run-dir runs/demo --mock` | scope + survey + architect |
| `python3 -m gradswarm build --run-dir runs/demo --mock` | builder：生成工程代码 |
| `python3 -m gradswarm run --run-dir runs/demo --mock` | runner：子进程真执行并记日志 |
| `python3 -m gradswarm write --run-dir runs/demo --mock` | writer：写论文前三章 |
| `python3 -m gradswarm review --run-dir runs/demo --mock` | reviewer：审稿 |
| `python3 -m gradswarm defend --run-dir runs/demo --mock` | defender：生成答辩问题 |
| `python3 -m gradswarm export --run-dir runs/demo` | 渲染 md / tex / docx / 图表 / PDF |
| `python3 -m gradswarm verify --run-dir runs/demo` | 引用核验 + 数字溯源 |
| `python3 -m gradswarm verify --run-dir runs/demo --offline` | 离线核验（不联网） |

## 6. 产物怎么交学校

- **交 Word**：打开 `runs/<run_id>/artifacts/thesis/thesis.docx`，核对封面占位项（学校、学院、姓名、学号、指导教师、答辩日期）后打印提交。
- **交 PDF**：`all` / `export` 已自动用 xelatex 编译出 `thesis.pdf`；需要手动重编译时，在 `artifacts/thesis/` 目录下执行：

```bash
cd runs/demo/artifacts/thesis
xelatex -interaction=nonstopmode -halt-on-error thesis.tex
xelatex -interaction=nonstopmode -halt-on-error thesis.tex
```

跑两遍：第二遍解决目录与交叉引用。中文字体缺失时先装 Noto Serif CJK SC；来不及排字体就先交 docx。

## 7. 常见报错

**现象**：`运行目录里没有 project.json：<路径>`
**原因**：还没执行 `init`，或 `--run-dir` 路径写错。
**处理**：执行初始化：

```bash
python3 -m gradswarm init --topic config/topics/demo_airq.yaml --run-dir runs/demo --mode mock
```

**现象**：`题目文件 config/topics/xxx.yaml 不存在；请先执行 python -m gradswarm init --topic ...`
**原因**：topic 文件路径写错，或文件还没创建。
**处理**：从模板复制后再填：

```bash
cp config/topics/demo_airq.yaml config/topics/my_topic.yaml
```

**现象**：`PDF 编译失败，先用 docx 交稿；tex 已保留在 artifacts/thesis/`
**原因**：xelatex 编译报错（常见为缺中文字体或图片路径），PDF 没生成；tex 源码保留未删。
**处理**：先交 `thesis.docx`；查看 `artifacts/thesis/thesis.log` 里的报错行，装好 Noto Serif CJK SC 后在该目录重跑两遍 xelatex。

**现象**：live 模式报 401 / 403 / 额度不足
**原因**：API key 未填、填错，或免费额度用完。
**处理**：回退离线模式跑通流程：

```bash
python3 -m gradswarm all --run-dir runs/demo --mock
```

## 8. 学术诚信底线

- 论文轨只能读 `project.json`，不得自行编造数字；正文每个数字必须来自 `design.metrics / experiments / runs` 的真实记录，并写成 `{{claim:Cx}}` 溯源标记。
- 引用条目必须经过存在性核验（Crossref / DataCite）；核验失败的条目标记 `（待核验）`，不伪装成已发表文献。
- 不确定的数据留空并标注 `TODO-待填`，平台不生成假数据。
- 演示用合成数据在 `data_sources` 中标注 `synthetic`，论文正文对应处写明"演示数据"。
- 封面的学校、学院、姓名、学号、指导教师、答辩日期一律占位，由本人据实填写。

## 9. 命令速查

```bash
python3 --version
python3 -m pip install -r requirements.txt
python3 -m gradswarm doctor
python3 -m gradswarm init --topic config/topics/demo_airq.yaml --run-dir runs/demo --mode mock
python3 -m gradswarm plan --run-dir runs/demo --mock
python3 -m gradswarm build --run-dir runs/demo --mock
python3 -m gradswarm run --run-dir runs/demo --mock
python3 -m gradswarm write --run-dir runs/demo --mock
python3 -m gradswarm review --run-dir runs/demo --mock
python3 -m gradswarm defend --run-dir runs/demo --mock
python3 -m gradswarm export --run-dir runs/demo
python3 -m gradswarm verify --run-dir runs/demo
python3 -m gradswarm verify --run-dir runs/demo --offline
python3 -m gradswarm status --run-dir runs/demo
python3 -m gradswarm status --run-dir runs/demo --json
python3 -m gradswarm all --run-dir runs/demo --mock
bash scripts/demo.sh
```
