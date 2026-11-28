# ARCHITECTURE.md —— 冻结契约（所有并行实现必须遵守，不得自行改名）

包根：`/home/user/Doubao/chats/38455699703764482`。Python 3.12。依赖仅允许：`pydantic>=2`、`pyyaml`、`jinja2`、`requests`、`matplotlib`、`python-docx`。禁止引入新依赖、禁止装框架。

## 1. 目录与归属
```
project.json 的根 = 每次运行目录 runs/<run_id>/project.json （由 CLI 指定 --run-dir）
schemas/project.schema.json         # JSON Schema（P0 冻结）
gradswarm/core/schema.py            # pydantic v2 模型（P0 冻结，唯一数据真源）
gradswarm/agents/base.py            # BaseAgent / Context / AgentResult（P0 冻结）
gradswarm/core/{store,router,providers,orchestrator,gates,logbook,config}.py   # A1
gradswarm/agents/design/{scope,survey,architect,builder,runner}.py            # A2
gradswarm/exec/{sandbox,artifacts}.py                                          # A2
gradswarm/knowledge/*.yaml                                                     # A2 可选
gradswarm/agents/thesis/{writer,reviewer,defender}.py                          # A3
gradswarm/render/{markdown,latex,docx,charts}.py                               # A3
gradswarm/verify/{citations,traceability}.py                                   # A3
templates/thesis/generic/*  templates/citations/*.yaml                         # A3
gradswarm/cli.py  gradswarm/__main__.py  README.md  scripts/demo.sh            # A4
```

## 2. 数据模型（`core/schema.py`，P0 已写好）
顶层：`Project(schema_version, run, topic, requirements, design, thesis, meta)`，`extra="allow"`（允许各 agent 追加可选字段，但**下列字段名不得改**）。

- `run`: `id, created_at, mode('mock'|'live'), seed, profile`
- `topic`: `id, title, title_en, degree, major, school_template, citation_style, language, keywords[], background, problem, objectives[], constraints{weeks,budget_cny,hardware[],software[]}, data_sources[]`
- `requirements[]`: `id(R1..), text, type(functional|nonfunctional), priority(must|should|nice), source, status(confirmed|assumed)`
- `design.scope`: `in_scope[], out_of_scope[], deliverables[], risks[{id,desc,mitigation}]`
- `design.survey`: `approaches[{id(A1..),name,summary,pros[],cons[],relevance(high|mid|low),citations[]}], gaps[], conclusion`
- `design.architecture`: `modules[{id(M1..),name,responsibility,depends_on[],interfaces[{id,name,kind(input|output|api),contract}]}], tech_stack[{layer,choice,reason,cost_cny}], milestones[{id,week,goal,acceptance}], data_flow`
- `design.interfaces[]`: `id(IF1..), name, producer, consumer, contract`
- `design.metrics[]`: `id(MET1..), name, target, unit, method, value:float|null, measured_at|null, evidence: {kind: 'run'|'log'|'dataset', ref: <run_id/path>, sha256|null} | null`
- `design.experiments[]`: `id(EXP1..), name, setup, metrics[], run_ids[], status(planned|done|failed), conclusion|null`
- `design.runs[]`: `id(RUN1..), experiment_id, cmd, exit_code, duration_s, log_path, stdout_tail, started_at`
- `design.artifacts[]`: `id(ART1..), kind(code|log|chart|doc|dataset|config), path(相对 run 目录), produced_by, sha256, bytes, created_at`
- `thesis.outline[]`: `no('1'), title, sections[{no:'1.1', title, points[]}]`
- `thesis.chapters[]`: `no, title, status(draft|reviewed|final), file, words:int, claims[]`
- `thesis.claims[]`: `id(C1..), chapter, text, evidence{kind:metric|experiment|run|artifact|citation, ref}, verified:bool`
- `thesis.citations[]`: `id(CT1..), raw, title, authors[], venue, year, doi, url, exists:bool|null, verified_by(none|crossref|datacite|manual), checked_at`
- `thesis.review`: `issues[{id,severity(blocker|major|minor),where,desc,status(open|fixed)}], rounds:int`
- `thesis.defense`: `questions[{id(Q1..),q,category,suggested_answer,evidence_refs[]}]`
- `meta`: `stage, stages_done[], gates{<stage>:{status:pass|fail|skip,issues[],rounds}}, history[{ts,stage,action,note}]`

**引用规则（硬）**：论文正文中的任何数字只能来自 `design.metrics[].value` / `experiments[].conclusion` / `runs[].duration_s|exit_code`；每处必须写成 `{{claim:Cx}}` 标记，claim 的 `evidence.ref` 指向上述 id。`verify/traceability.py` 负责拒绝凭空数字。

## 3. 冻结的公共 API（签名不得改）

`gradswarm/core/store.py`
```python
class ProjectStore:
    def __init__(self, root: Path): ...                  # root=run 目录
    @property
    def project(self) -> Project: ...
    @classmethod
    def create(cls, topic: TopicCfg, run_dir: Path, mode: str, seed: int, profile: str) -> "ProjectStore": ...
    @classmethod
    def load(cls, run_dir: Path) -> "ProjectStore": ...
    def save(self): ...                                  # 原子写 project.json（tmp+replace）
    def apply_patch(self, stage: str, patch: dict) -> Project: ...   # 深合并 + meta.history 追加
    def add_artifacts(self, arts: list[Artifact]) -> list[Artifact]: ...
    def get_artifact(self, aid: str) -> Artifact: ...
    def register_run(self, run: RunLog): ...
    def relpath(self, p: Path) -> str: ...               # 相对 run 目录的 posix 路径
```

`gradswarm/core/router.py`
```python
class ModelRouter:
    def __init__(self, models_cfg: dict, profile: str | None = None): ...
    @property
    def is_mock(self) -> bool: ...
    def complete(self, *, agent: str, system: str, messages: list[dict],
                 schema: dict | None = None, temperature: float = 0.2, tier: str = "main") -> str
    def info(self) -> dict   # {profile, provider, model, base_url, is_mock, tiers{}}
```

`gradswarm/core/config.py`（A1，A4 直接用）
```python
ROOT: Path                                   # 仓库根（含 pyproject.toml 的目录）
def load_env(root: Path = ROOT) -> dict      # 解析 .env（存在则读），返回 key->value
def load_models_cfg(root: Path = ROOT) -> dict
def load_topic(path: str | Path) -> TopicCfg  # 支持 .yaml/.yml/.json；也接受 topic id（在 config/topics/ 下找）
def resolve_profile(cfg: dict, env: dict, cli_profile: str | None = None) -> tuple[str, dict]  # (name, profile_dict)
def load_profile_cfg(root: Path = ROOT) -> dict  # 论文模板插件配置 templates/thesis/<name>/template.yaml，缺省回落 generic
```

`gradswarm/core/logbook.py`
```python
class Logbook:
    def __init__(self, run_dir: Path): ...
    def log(self, stage: str, event: str, **fields): ...   # 追加 logs/<stage>.log 与 logs/events.jsonl
    def stage_text(self, stage: str) -> str
```

`gradswarm/core/gates.py`
```python
class GateIssue:  stage, code, message, severity('blocker'|'major'|'minor')
GATES: dict[str, Callable[[Project], list[GateIssue]]]     # key = stage 名
def check(stage: str, project: Project) -> list[GateIssue]: ...
```

`gradswarm/core/orchestrator.py`
```python
STAGES = ["scope","survey","architect","builder","runner","writer","reviewer","defender"]
class Orchestrator:
    def __init__(self, store, router, profile_cfg: dict, logbook, agents: dict[str, BaseAgent]): ...
    def run_stage(self, stage: str) -> dict     # {stage,status,issues,rounds,artifacts[]}
    def run(self, upto: str | None = None) -> dict   # 顺跑全部，返回 {stage: outcome}
    def status(self) -> dict
```

`gradswarm/agents/base.py`（P0 已写好）
```python
@dataclass
class Context: store, router, profile(dict), run_dir(Path), logbook, sandbox
class AgentResult: patch: dict; artifacts: list; notes: str = ""; issues: list[str] = field(default_factory=list)
class BaseAgent:
    name: str; stage: str
    def prompt(self, ctx) -> tuple[str, list[dict]]       # (system, messages)
    def output_model(self) -> type[BaseModel]             # 该 agent 的 JSON 输出结构
    def mock_output(self, ctx) -> dict                    # 离线确定性输出（同一 seed 必须同结果）
    def extra_validate(self, patch: dict, ctx) -> list[str]
    def run(self, ctx) -> AgentResult                     # base 内实现：mock→mock_output；live→router+校验+1 次 repair
```

`gradswarm/exec/sandbox.py`
```python
@dataclass
class ExecResult: exit_code:int; stdout:str; stderr:str; duration_s:float; log_path:Path; cmd:str
class Sandbox:
    def __init__(self, run_dir: Path, mode: str = "auto"): ...   # auto|subprocess|docker
    def runtime(self) -> str
    def run_python(self, script: Path, *, args: list[str] | None = None, timeout: int = 120, cwd: Path | None = None, tag: str = "run") -> ExecResult
```

`gradswarm/render/*`
```python
render_markdown(project, out_dir: Path) -> Path          # 论文 md（含图表引用）
render_latex(project, out_dir: Path, template_dir: Path) -> Path
render_docx(project, out_dir: Path, template_dir: Path) -> Path
render_charts(project, out_dir: Path) -> list[Path]      # matplotlib，读 project 数据，写到 figures/
```

`gradswarm/verify/*`
```python
check_traceability(project) -> list[GateIssue]
verify_citations(project, *, network: bool = True, timeout: float = 8.0) -> dict  # {'checked':n,'verified':n,'unverified':[ids]}；原地更新 thesis.citations 字段
```

## 4. Agent 契约
每个 agent 的 `mock_output` 必须返回**可直接被 `apply_patch` 合并进 project.json 的 dict**，结构对应第 2 节字段。live 模式必须把 `schema` 传给 router（JSON 输出）。
- 设计轨 agent 只能写 `design.*`；论文轨 agent 只能写 `thesis.*` 与 `design.artifacts`（渲染产物）。
- 任何 agent 不得写 `meta`（orchestrator 独占）。

## 5. CLI 契约（A4）
```
python -m gradswarm init   --topic config/topics/demo_airq.yaml --run-dir runs/demo [--mode mock|live] [--profile gemini_free]
python -m gradswarm plan   --run-dir runs/demo            # scope+survey+architect
python -m gradswarm build  --run-dir runs/demo            # builder
python -m gradswarm run    --run-dir runs/demo            # runner（真执行）
python -m gradswarm write  --run-dir runs/demo            # writer（三章）
python -m gradswarm review --run-dir runs/demo
python -m gradswarm defend --run-dir runs/demo
python -m gradswarm export --run-dir runs/demo            # md+latex+docx+figures
python -m gradswarm all    --run-dir runs/demo [--mock]   # 全流程（含 export/verify）
python -m gradswarm status --run-dir runs/demo [--json]
python -m gradswarm verify --run-dir runs/demo [--offline]
python -m gradswarm doctor                                 # 环境/依赖/key 自检
```
退出码：0 全通过；1 有 blocker；2 用法/环境错误。所有命令在 `--run-dir` 不存在时给清晰报错并提示先 `init`。

## 6. Mock 硬要求
- 不联网、不读任何 key；同 `seed` 输出字节级稳定（允许时间戳字段例外）。
- builder 必须生成 **stdlib-only** Python 脚本（写到 `artifacts/code/`），runner 必须真执行它并把 stdout 里的 `{"metrics": {...}}` JSON 解析成 `design.metrics[].value`；执行失败也必须留下 run 日志与 `status=failed`。
- 演示数据必须显式标注为合成数据（`data_sources` 里写清 `synthetic`），论文正文对应处写"演示数据"。

## 7. 代码风格
类型标注齐全；路径一律 `pathlib.Path`；不写 `sys.path` hack；每个模块顶部 docstring 说明职责；错误抛 `GradswarmError`（定义在 `core/errors.py`，由 A1 负责，其余模块 import 它，**不要自己另定义**）。
