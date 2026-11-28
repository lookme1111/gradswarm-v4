# gradswarm · 毕设双轨工作台

**给一题目，产出「真能跑的工程」+「数字可溯源的论文」。**

![python](https://img.shields.io/badge/python-3.10%2B-blue) ![react](https://img.shields.io/badge/react-19-61dafb) ![backend](https://img.shields.io/badge/backend-纯标准库%20%C2%B7%20零框架-3c8772) ![mode](https://img.shields.io/badge/mock-0%20元%20离线可跑-success) ![license](https://img.shields.io/badge/license-MIT-black)

传统毕设工作台的问题是：生成的代码跑不起来，生成的论文数字对不上日志。gradswarm 把这两件事绑在同一份 `project.json` 上——**工程是真的执行的，论文只能引用真实执行留下的记录**，任何编造的数字都会在核验环节被拦下来。

- **双轨并行**：设计轨（代码/实验/指标）与论文轨（章节/引用/答辩题）读同一份事实源，不各写各的。
- **真跑**：`runner` 起子进程执行生成的工程，记录 `exit_code / duration_s / stdout_tail`，指标值只能来自这次执行。
- **可溯源**：正文每个数字必须带 `{{claim:Cx}}` 标记并指向真实 evidence，核验不过就 `EXIT 1`。
- **0 元起步**：默认 `mock` 离线跑通全链路，不联网、不读密钥；看到成品后再接大模型（DeepSeek / OpenAI / Kimi / 通义 / GLM / Groq / Ollama 皆可）。
- **单机**：一个 Python 进程 + 一个浏览器页面，数据全部落本地 `runs/`，不上云。

## 界面

仪表盘：左侧是当前 run 的题录，右侧是 9 个 agent / 8 道闸门的实时流水线，中间可直接「运行全流程」。

![仪表盘](docs/screenshots/dashboard.png)

过程图：从题目 → 目标 → 调研 → 架构 → 产物 → 证据 → 论文，每一跳都标出数据来自 `project.json` 的哪个字段，空值显示「待填」而不是占位假数据。

![过程图](docs/screenshots/flow.png)

核验报告：claim 逐条对账、闸门逐道判定、引用逐条查存在性。全过才是 `EXIT 0`。

![核验](docs/screenshots/verify.png)

设计轨实际产出的可运行 Web 应用（向导新建「实验室设备借用与归还后台管理系统」后真跑出来的页面，不是设计稿）：

![产物](docs/screenshots/generated-web-app.png)

## 功能总览

侧边栏把能力分成**功能**（面向毕设本身）与**系统**（面向平台配置）两组。

### 功能（9 项）

| 页面 | 路由 | 干什么 |
|---|---|---|
| 仪表盘 | `/` | 当前 run 题录 + 流水线看板 + 一键跑全流程 + 实时 stdout |
| 选题对话 | `/wizard` | 分步向导：方向 → 课题 → 类型 → 架构/优化点 → 生成题目并开跑 |
| 选题库 | `/topics` | 已生成过的题目与 run 索引，可回看、可复用 |
| 过程图 | `/flow` | 题目到论文的证据链视图，逐节点标注字段来源 |
| 文献发现 | `/discover` | 按题目检索文献、批量入库、核验存在性 |
| 事实源 | `/source` | `project.json` 的结构化浏览（需求/模块/接口/指标/实验/产物） |
| 核验 | `/verify` | EXIT 判定、8 闸门、溯源问题、占位拦截、引用待核验，支持 `?run=` 深链 |
| 论文 | `/thesis` | 章节阅读、claim 标注入、导出 md / tex / docx |
| 产物中心 | `/artifacts` | 代码、图表、日志、论文成品的统一出口 |

### 系统（6 项）

| 入口 | 干什么 |
|---|---|
| LLM 模型 | 8 家服务商一键接入：拉模型列表 → 测连接 → 保存启用（写 `.env`） |
| 智能体 | 每个 agent 的模型档位、温度、超时与提示词约束 |
| 技能 | 内置技能开关（检索、绘图、代码生成等） |
| 拦截规则 | 8 道闸门的阈值与 strict/lenient 策略 |
| 运行日志 | 全阶段 `events.jsonl` 聚合视图，支持按 run 过滤 |
| 系统配置 | 主题、语言、沙箱模式（subprocess / docker） |

## 流水线

```
编排器 orchestrator（独占 meta，调度闸门与返工）
├── 设计轨
│   scope     划定 in/out of scope、交付物、风险        → g1
│   survey    技术路线调研与方案对比（方案数阈值可配）    → g2
│   architect 模块划分、接口契约、选型与里程碑            → g3
│   builder   生成可运行工程（Web / IC RTL / 数据流水线） → g4
│   runner    子进程真执行，回填真实指标                 → g5
└── 论文轨（只读事实源）
    writer    按模板成章，每个数字写 claim 标记          → g6
    reviewer  审稿，blocker 必须清零                    → g7
    defender  生成答辩问题与建议答法（≥10 条）          → g8
```

8 道闸门任一不通过即 `EXIT 1`，编排器把问题回灌给对应 agent 返工；全部通过才允许导出成品。

## 快速开始

### 方式一：Docker（推荐，一条命令）

```bash
git clone https://github.com/lookme1111/gradswarm-v4.git
cd gradswarm-v4
docker compose up -d --build
# 浏览器打开 http://localhost:8765
```

`runs/`、`.env` 通过 compose 挂载到宿主机，容器重启不丢数据。

### 方式二：本地 Python（Windows）

```powershell
git clone https://github.com/lookme1111/gradswarm-v4.git
cd gradswarm-v4
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python -m gradswarm doctor            # 环境自检
python webapp/server.py --port 8765   # 打开 http://127.0.0.1:8765
```

### 方式二：本地 Python（macOS / Linux）

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 -m gradswarm doctor
python3 webapp/server.py --port 8765
```

> 后端是**纯标准库**实现（`http.server` + `ThreadingHTTPServer`），不需要 FastAPI/uvicorn；只用 pydantic / pyyaml / jinja2 / requests / matplotlib / python-docx 六个依赖。前端产物已随仓库提供，不装 Node 也能直接用界面。

### 前端二次开发

```bash
cd frontend
npm install
npm run dev     # http://localhost:3015，自动代理到 8765 后端
npm run build   # 产出 dist/，后端直接托管
```

## 接入大模型（可选）

不接模型就一直用 `mock`：全链路能跑、产物结构完整，但 `builder` 给的是通用数据流水线参考实现，**不会**按你的专业生成领域专用工程。

接上模型后 `live` 模式才贴合题目：由模型产出业务信息结构（表名、字段、接口、指标），再由模板渲染成可运行工程与成章论文。

### 图形界面接（最省事）

1. 打开右上角齿轮，进「模型接入」
2. 选服务商（DeepSeek / OpenAI / Kimi·Moonshot / 通义千问 / 智谱 GLM / Groq / Ollama 本地 / 自定义 OpenAI 兼容端点）
3. 填 API Key → 点「获取模型列表」挑模型 → 点「测试连接」
4. 点「保存并启用」，配置写入 `.env` 的 `OPENAI_*` 并激活 `openai_any` 档

### 手写 `.env` 接

```bash
cp .env.example .env
```

```ini
# 任选其一，填完即用
OPENAI_API_KEY=sk-xxx
OPENAI_BASE_URL=https://api.deepseek.com/
OPENAI_MODEL=deepseek-chat

GEMINI_API_KEY=xxx            # 免费层，主力写正文
GROQ_API_KEY=xxx              # 免费层，廉价档打标签
OLLAMA_BASE_URL=http://localhost:11434/v1   # 本地兜底，断网可用
```

```powershell
python -m gradswarm init --topic config/topics/demo_airq.yaml --run-dir runs/demo --mode live --profile openai_any
python -m gradswarm all --run-dir runs/demo --profile openai_any
```

出问题随时退回离线：`python -m gradswarm all --run-dir runs/demo --mock`。

## 换成自己的题目

题目、学校模板、引用格式全是配置，代码不绑定任何专业。

```bash
cp config/topics/demo_airq.yaml config/topics/my_topic.yaml
# 编辑 title / major / keywords / background / problem / objectives / constraints / data_sources
python -m gradswarm init --topic config/topics/my_topic.yaml --run-dir runs/my --mode live --profile openai_any
python -m gradswarm all --run-dir runs/my --profile openai_any
```

- 换学校模板：复制 `templates/thesis/generic/` 为 `templates/thesis/<学校>/`，改 `template.yaml` 与 `thesis.tex.j2`，题目里 `school_template` 指向它。
- 换引用格式：题目里 `citation_style: gbt7714 | apa`。

## 产物结构

```
runs/<run_id>/
├── project.json                  # 唯一事实源（需求/选型/接口/指标/实验/日志/claim）
├── logs/events.jsonl             # 全阶段执行记录（闸门、返工、耗时）
├── data/                         # 数据源（合成数据标注 synthetic）
├── thesis/                       # 分章草稿 md
└── artifacts/
    ├── code/ 或 rtl/             # builder 产出的可执行工程
    ├── figures/                  # runner/render 画出的图表与页面截图
    └── thesis/thesis.md|tex|docx # 交稿件（docx 可直接打印；有 xelatex 时附 pdf）
```

**交稿**：`artifacts/thesis/thesis.docx`。要 PDF 就装 xelatex + Noto Serif CJK SC 后在 `artifacts/thesis/` 连编两遍。

## CLI 速查

| 命令 | 作用 |
|---|---|
| `gradswarm doctor` | 环境与依赖自检 |
| `gradswarm init --topic <yaml> --run-dir <dir> --mode mock\|live --profile <p>` | 初始化 run |
| `gradswarm all --run-dir <dir> --mock` | 跑完整双轨 |
| `gradswarm plan\|build\|run\|write\|review\|defend --run-dir <dir>` | 单阶段执行 |
| `gradswarm export --run-dir <dir>` | 渲染 md/tex/docx/图表 |
| `gradswarm verify --run-dir <dir> [--offline]` | 溯源与引用核验 |
| `gradswarm status --run-dir <dir> [--json]` | 进度与计数 |

## 代码地图

```
gradswarm/
├── core/      schema(数据模型) store(原子读写) router(模型路由) gates(闸门) orchestrator(编排)
├── agents/
│   ├── design/  scope survey architect builder runner
│   └── thesis/  writer reviewer defender
├── exec/      子进程 / 容器沙箱，产物登记
├── render/    markdown / latex / docx / charts
└── verify/    引用存在性 · 数字溯源
webapp/server.py    REST + SSE 日志流 + 静态托管（标准库实现）
frontend/           React 19 + Vite 7 + Tailwind，Radix 组件
templates/          论文模板与引用格式
schemas/            project.schema.json 与示例
tests/              pytest（core / agents / render / verify）
```

更细的模块契约见 [`ARCHITECTURE.md`](ARCHITECTURE.md)。

## 自测

```bash
pip install -r requirements.txt
pytest -q
```

一组真实回归（本机实测）：

```powershell
python -m gradswarm init --topic config/topics/demo_airq.yaml --run-dir runs/smoke --mode mock
python -m gradswarm all --run-dir runs/smoke --mock
python -m gradswarm verify --run-dir runs/smoke --offline
# 期望：EXIT 0，8/8 闸门
```

## 常见报错

| 现象 | 原因 | 处理 |
|---|---|---|
| `运行目录里没有 project.json` | 没 `init` 或 `--run-dir` 写错 | 先 `gradswarm init` |
| `题目文件 xxx.yaml 不存在` | topic 路径错 | 从 `config/topics/demo_airq.yaml` 复制 |
| live 报 401/403/额度不足 | key 没填/填错/额度用完 | 退回 `--mock` 跑通，再查 `.env` |
| `PDF 编译失败，先用 docx 交稿` | 缺 xelatex 或中文字体 | 交 docx；装 Noto Serif CJK SC 后重编 |
| 界面 502 / 空白 | 后端没起或端口被占 | `python webapp/server.py --port 8765` |

## 学术诚信边界

- 论文轨**只读** `project.json`，不得自行编造数字；每个数字必须来自 `design.metrics / experiments / runs` 并带 claim 标记。
- 引用必须经 Crossref / DataCite 存在性核验，失败的标「（待核验）」，不伪装成已发表文献。
- 不确定的留 `TODO-待填`，平台不生成假数据；演示合成数据在正文标注「演示数据」。
- 封面学校、姓名、学号、指导教师等一律占位，由本人据实填写。
- **本工具是写作与工程脚手架，产出需本人复核并对内容负责**；不要用它提交未经验证的结论。

## Roadmap

- [ ] 论文模板按院校批量导入
- [ ] IC 方向支持 Verilator lint 与覆盖率统计
- [ ] 多 run 对比视图（同一题目不同方案横向对照）
- [ ] 引用库本地缓存与去重

## 贡献

Issue / PR 都欢迎。提交前请保证 `pytest -q` 全绿，并遵守上面两条硬规则：不引入新依赖、不伪造数据。

## License

[MIT](LICENSE) © 2026 lookme1111
