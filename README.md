<div align="center">

<h1>gradswarm</h1>

<b>一个题目进去，两样东西出来：真能跑的工程 + 数字可溯源的论文</b>

<p>
<a href="#-界面一览">界面</a> ·
<a href="#-流水线">流水线</a> ·
<a href="#-快速开始">快速开始</a> ·
<a href="#-接入大模型可选项">接入模型</a> ·
<a href="#-学术诚信边界">诚信边界</a>
</p>

![python](https://img.shields.io/badge/python-3.10%2B-blue)
![react](https://img.shields.io/badge/react-19-61dafb)
![backend](https://img.shields.io/badge/backend-纯标准库%20·%20零框架-3c8772)
![offline](https://img.shields.io/badge/mock-0%20元%20离线可跑-success)
![license](https://img.shields.io/badge/license-MIT-black)

</div>

> 传统毕设工作台的毛病是：生成的代码跑不起来，论文里的数字对不上日志。
> gradswarm 把这两件事钉在同一份 `project.json` 上——**工程是真执行的，论文只能引用真实执行留下的记录**，编造的数字会在核验环节当场被拦。

## 为什么不一样

| | 常见做法 | gradswarm |
|---|---|---|
| 代码 | 模板套壳，注释漂亮但跑不起来 | `runner` 起子进程**真执行**，记录 `exit_code / duration_s / stdout_tail` |
| 数字 | 论文里手写「提升 30%」 | 每个数字必须带 `{{claim:Cx}}` 标记并指向真实 evidence，核验不过即 `EXIT 1` |
| 双轨 | 设计与论文各写各的，越写越不一致 | 两轨**读同一份事实源**，论文轨只读不写 |
| 引用 | 编几篇像真的文献 | 过 Crossref / DataCite **存在性核验**，失败的标「（待核验）」 |
| 启动成本 | 先买 API key 再说 | 默认 `mock` 离线跑通全链路，**0 元**看成品，满意再接模型 |
| 数据 | 上传云端 | 单机一个 Python 进程，数据全落本地 `runs/` |

一句话：**它不替你写论文，它盯着你别瞎写。**

## 界面一览

| 仪表盘 | 过程图 |
|---|---|
| ![仪表盘](docs/screenshots/dashboard.png) | ![过程图](docs/screenshots/flow.png) |
| 当前 run 题录 + 9 个 agent / 8 道闸门的实时流水线，中间可直接「运行全流程」 | 题目 → 目标 → 调研 → 架构 → 产物 → 证据 → 论文，每跳标出字段来源，空值显示「待填」 |

| 核验报告 | 真实产出的可运行应用 |
|---|---|
| ![核验](docs/screenshots/verify.png) | ![产物](docs/screenshots/generated-web-app.png) |
| claim 逐条对账、闸门逐道判定、引用逐条查存在性，全过才是 `EXIT 0` | 向导新建「实验室设备借用与归还后台管理系统」后**真跑出来**的页面，不是设计稿 |

## 流水线

```
题目 yaml
   │
   ├─ 设计轨 ─ scope(g1) → survey(g2) → architect(g3) → builder(g4) → runner(g5)
   │                                                                    │
   │                                                        project.json（唯一事实源）
   │                                                                    │
   └─ 论文轨 ─────── writer(g6) → reviewer(g7) → defender(g8) ───────────┴──→ artifacts/
```

| # | 阶段 | 干什么 | 闸门 |
|---|---|---|---|
| 1 | `scope` | 划定 in/out of scope、交付物、风险 | g1 |
| 2 | `survey` | 技术路线调研与方案对比（方案数阈值可配） | g2 |
| 3 | `architect` | 模块划分、接口契约、选型与里程碑 | g3 |
| 4 | `builder` | 生成可运行工程（Web / IC RTL / 数据流水线） | g4 |
| 5 | `runner` | 子进程**真执行**，回填真实指标 | g5 |
| 6 | `writer` | 按模板成章，每个数字写 claim 标记（只读事实源） | g6 |
| 7 | `reviewer` | 审稿，blocker 必须清零 | g7 |
| 8 | `defender` | 生成答辩问题与建议答法（≥10 条） | g8 |

编排器独占 meta、调度闸门与返工；**任一闸门不过即 `EXIT 1`，全部通过才允许导出成品**。

## 功能总览

侧边栏分两组：**功能**（面向毕设本身）、**系统**（面向平台配置）。

**功能 · 9 项**

| 页面 | 路由 | 干什么 |
|---|---|---|
| 仪表盘 | `/` | 当前 run 题录 + 流水线看板 + 一键跑全流程 + 实时 stdout |
| 选题对话 | `/wizard` | 分步向导：方向 → 课题 → 类型 → 架构/优化点 → 生成题目并开跑 |
| 选题库 | `/topics` | 已生成过的题目与 run 索引，可回看、可复用 |
| 过程图 | `/flow` | 题目到论文的证据链视图，逐节点标注字段来源 |
| 文献发现 | `/discover` | 按题目检索文献、批量入库、核验存在性 |
| 事实源 | `/source` | `project.json` 结构化浏览（需求/模块/接口/指标/实验/产物） |
| 核验 | `/verify` | EXIT 判定、8 闸门、溯源问题、占位拦截、引用待核验，支持 `?run=` 深链 |
| 论文 | `/thesis` | 章节阅读、claim 标注入、导出 md / tex / docx |
| 产物中心 | `/artifacts` | 代码、图表、日志、论文成品的统一出口 |

**系统 · 6 项**

| 入口 | 干什么 |
|---|---|
| LLM 模型 | 8 家服务商一键接入：拉模型列表 → 测连接 → 保存启用（写 `.env`） |
| 智能体 | 每个 agent 的模型档位、温度、超时与提示词约束 |
| 技能 | 内置技能开关（检索、绘图、代码生成等） |
| 拦截规则 | 8 道闸门的阈值与 strict/lenient 策略 |
| 运行日志 | 全阶段 `events.jsonl` 聚合视图，按 run 过滤 |
| 系统配置 | 主题、语言、沙箱模式（subprocess / docker） |

## 快速开始

### Docker（推荐，一条命令）

```bash
git clone https://github.com/lookme1111/gradswarm-v4.git
cd gradswarm-v4
docker compose up -d --build
# 浏览器打开 http://localhost:8765
```

`runs/`、`.env` 通过 compose 挂载到宿主机，容器重启不丢数据。

### 本地 Python

```bash
git clone https://github.com/lookme1111/gradswarm-v4.git
cd gradswarm-v4
python -m venv .venv
```

| 平台 | 激活与启动 |
|---|---|
| Windows | `.\.venv\Scripts\Activate.ps1` → `python -m gradswarm doctor` → `python webapp/server.py --port 8765` |
| macOS / Linux | `source .venv/bin/activate` → `python -m gradswarm doctor` → `python webapp/server.py --port 8765` |

> 后端是**纯标准库**实现（`http.server` + `ThreadingHTTPServer`），不需要 FastAPI/uvicorn；只有 pydantic / pyyaml / jinja2 / requests / matplotlib / python-docx 六个依赖。前端产物已随仓库提供，**不装 Node 也能用界面**。

需要二次开发前端时：

```bash
cd frontend && npm install
npm run dev     # http://localhost:3015，自动代理到 8765
npm run build   # 产出 dist/，后端直接托管
```

## 接入大模型（可选项）

不接模型就一直 `mock`：全链路能跑、产物结构完整，但 `builder` 给的是通用数据流水线参考实现，**不会**按你的专业生成领域专用工程。
接上模型后 `live` 模式才贴合题目：模型产出业务信息结构（表名、字段、接口、指标），模板再渲染成可运行工程与成章论文。

**图形界面接（最省事）**：右上角齿轮 →「模型接入」→ 选服务商（DeepSeek / OpenAI / Kimi·Moonshot / 通义千问 / 智谱 GLM / Groq / Ollama 本地 / 自定义 OpenAI 兼容端点）→ 填 key → 获取模型列表 → 测试连接 → 保存并启用。

**手写 `.env` 接**：

```ini
OPENAI_API_KEY=sk-xxx
OPENAI_BASE_URL=https://api.deepseek.com/
OPENAI_MODEL=deepseek-chat

# 或：免费层/本地兜底，任选其一
GEMINI_API_KEY=xxx
GROQ_API_KEY=xxx
OLLAMA_BASE_URL=http://localhost:11434/v1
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

- 换学校模板：复制 `templates/thesis/generic/` 为 `templates/thesis/<学校>/`，改 `template.yaml` 与 `thesis.tex.j2`，题目里 `school_template` 指向它
- 换引用格式：题目里 `citation_style: gbt7714 | apa`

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

**交稿**：`artifacts/thesis/thesis.docx`。要 PDF 就装 xelatex + Noto Serif CJK SC，在 `artifacts/thesis/` 连编两遍。

## CLI 速查

| 命令 | 作用 |
|---|---|
| `gradswarm doctor` | 环境与依赖自检 |
| `gradswarm init --topic <yaml> --run-dir <dir> --mode mock / live --profile <p>` | 初始化 run |
| `gradswarm all --run-dir <dir> [--mock]` | 跑完整双轨 |
| `gradswarm plan / build / run / write / review / defend --run-dir <dir>` | 单阶段执行 |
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

模块契约见 [`ARCHITECTURE.md`](ARCHITECTURE.md)。

## 自测

```bash
pip install -r requirements.txt
pytest -q
```

一组本机实测的端到端回归：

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
| live 报 401/403/额度不足 | key 没填 / 填错 / 额度用完 | 退回 `--mock` 跑通，再查 `.env` |
| `PDF 编译失败，先用 docx 交稿` | 缺 xelatex 或中文字体 | 交 docx；装 Noto Serif CJK SC 后重编 |
| 界面 502 / 空白 | 后端没起或端口被占 | `python webapp/server.py --port 8765` |

## 学术诚信边界

- 论文轨**只读** `project.json`，不得自行编造数字；每个数字必须来自 `design.metrics / experiments / runs` 并带 claim 标记
- 引用必须经 Crossref / DataCite 存在性核验，失败的标「（待核验）」，不伪装成已发表文献
- 不确定的留 `TODO-待填`，平台不生成假数据；演示合成数据在正文标注「演示数据」
- 封面学校、姓名、学号、指导教师等一律占位，由本人据实填写
- **本工具是写作与工程脚手架，产出需本人复核并对内容负责**；不要用它提交未经验证的结论

## Roadmap

- [ ] 论文模板按院校批量导入
- [ ] IC 方向支持 Verilator lint 与覆盖率统计
- [ ] 多 run 对比视图（同一题目不同方案横向对照）
- [ ] 引用库本地缓存与去重

## 贡献

Issue / PR 都欢迎。提交前请保证 `pytest -q` 全绿，并遵守两条硬规则：**不引入新依赖、不伪造数据**。

## License

[MIT](LICENSE) © 2026 lookme1111
