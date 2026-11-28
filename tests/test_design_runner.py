"""Runner agent offline tests: real subprocess execution, honest back-fill."""
import json

from gradswarm.agents.base import Context
from gradswarm.agents.design.architect import ArchitectAgent
from gradswarm.agents.design.builder import BuilderAgent
from gradswarm.agents.design.runner import RunnerAgent
from gradswarm.agents.design.scope import ScopeAgent
from gradswarm.agents.design.survey import SurveyAgent
from gradswarm.core.schema import Project, RunMeta, TopicCfg
from gradswarm.exec import artifacts as art_lib
from tests.conftest import FakeLogbook, FakeRouter, FakeStore


def _ctx_for_topic(tmp_path, topic):
    project = Project(run=RunMeta(id="smoke", mode="mock", seed=42), topic=topic)
    store = FakeStore(project, tmp_path)
    return Context(store=store, router=FakeRouter(), profile={},
                   run_dir=tmp_path, logbook=FakeLogbook(), sandbox=None)


def run_chain(ctx):
    agents = [ScopeAgent(), SurveyAgent(), ArchitectAgent(), BuilderAgent(), RunnerAgent()]
    for agent in agents:
        result = agent.run(ctx)
        ctx.store.apply_patch(agent.stage, result.patch)
        ctx.store.add_artifacts(result.artifacts)
    return ctx


def test_runner_executes_and_backfills_real_metrics(ctx):
    run_chain(ctx)
    project = ctx.project

    assert len(project.design.runs) == 1
    run = project.design.runs[0]
    assert run.exit_code == 0, run.stderr if hasattr(run, "stderr") else run.stdout_tail
    assert (ctx.run_dir / run.log_path).exists()

    for metric in project.design.metrics:
        assert isinstance(metric.value, float), metric.id
        assert metric.unit == "AQI"
        assert metric.evidence is not None
        assert metric.evidence.kind == "run"
        assert metric.evidence.ref == run.id
        assert metric.measured_at

    import json as _json
    log_text = (ctx.run_dir / run.log_path).read_text(encoding="utf-8")
    last_json = [ln for ln in log_text.splitlines() if ln.strip().startswith("{")][-1]
    payload = _json.loads(last_json)
    assert payload["unit"] == "AQI"
    assert payload["data"] == "synthetic"

    experiment = project.design.experiments[0]
    assert experiment.status == "done"
    assert experiment.conclusion and "MAE" in experiment.conclusion
    assert run.id in experiment.run_ids

    assert (ctx.run_dir / "data" / "synthetic_series.csv").exists()
    dataset_arts = [a for a in project.design.artifacts if a.kind == "dataset"]
    assert dataset_arts


def test_runner_deterministic_across_runs(tmp_path_factory):
    def metrics_for():
        from tests.conftest import FakeRouter, FakeStore, FakeLogbook, make_topic
        from gradswarm.agents.base import Context
        from gradswarm.core.schema import Project, RunMeta

        run_dir = tmp_path_factory.mktemp("run")
        project = Project(run=RunMeta(id="demo", mode="mock", seed=42), topic=make_topic())
        store = FakeStore(project, run_dir)
        ctx = Context(store=store, router=FakeRouter(), profile={},
                      run_dir=run_dir, logbook=FakeLogbook(), sandbox=None)
        run_chain(ctx)
        return {m.id: m.value for m in project.design.metrics}

    first = metrics_for()
    second = metrics_for()
    assert first == second


def test_custom_metric_names_decoupled(tmp_path):
    """换专业题目：指标名 latency/area_lut 必须从配置贯穿到脚本 JSON 与回填。"""
    topic = TopicCfg(
        id="smoke_fpga",
        title="轻量 RISC-V 核冒烟用例",
        keywords=["RISC-V", "FPGA"],
        objectives=["量化时延与资源占用"],
        evaluation={"primary_metric": "latency", "secondary_metric": "area_lut", "unit": "周期"},
    )
    ctx = _ctx_for_topic(tmp_path, topic)
    run_chain(ctx)
    project = ctx.project

    assert [m.name for m in project.design.metrics] == ["latency", "area_lut"]
    for metric in project.design.metrics:
        assert isinstance(metric.value, float), metric.id
        assert metric.unit == "周期"
        assert metric.evidence.kind == "run"

    pipeline = next(tmp_path.glob("artifacts/code/*_pipeline.py"))
    src = pipeline.read_text(encoding="utf-8")
    assert '"latency"' in src and '"area_lut"' in src

    log = (tmp_path / project.design.runs[0].log_path).read_text(encoding="utf-8")
    payload = json.loads([ln for ln in log.splitlines() if ln.strip().startswith("{")][-1])
    assert set(payload["metrics"].keys()) == {"latency", "area_lut"}
    assert payload["unit"] == "周期"
    assert project.design.experiments[0].status == "done"


def test_partial_match_marks_experiment_failed(tmp_path):
    """只匹配上一个指标：匹配项回填，缺项留空 + TODO，整轮判 failed。"""
    topic = TopicCfg(
        id="smoke_fpga",
        title="轻量 RISC-V 核冒烟用例",
        keywords=["RISC-V"],
        objectives=["量化时延与资源占用"],
        evaluation={"primary_metric": "latency", "secondary_metric": "area_lut", "unit": "周期"},
    )
    ctx = _ctx_for_topic(tmp_path, topic)
    for agent in (ScopeAgent(), SurveyAgent(), ArchitectAgent()):
        res = agent.run(ctx)
        ctx.store.apply_patch(agent.stage, res.patch)

    custom_src = (
        "import json\n"
        "print(json.dumps({\"metrics\": {\"latency\": 12.5}, "
        "\"baseline\": {\"latency\": 13.1}, \"unit\": \"周期\", \"data\": \"synthetic\"}))\n"
    )
    art_lib.register_text(
        "ART1", "code", "artifacts/code/smoke_fpga_pipeline.py", custom_src, "test", tmp_path
    )
    from gradswarm.core.schema import Artifact
    ctx.project.design.artifacts.append(
        Artifact(id="ART1", kind="code", path="artifacts/code/smoke_fpga_pipeline.py",
                 produced_by="test", sha256="", bytes=0)
    )

    result = RunnerAgent().run(ctx)
    ctx.store.apply_patch("runner", result.patch)
    project = ctx.project

    by_name = {m.name: m for m in project.design.metrics}
    assert isinstance(by_name["latency"].value, float)
    assert by_name["area_lut"].value is None
    assert "TODO-待填" in by_name["area_lut"].method
    assert project.design.experiments[0].status == "failed"
    assert any("脚本输出了" in i and "登记的是" in i for i in result.issues)


def test_runner_failure_leaves_blank_with_todo(ctx):
    arch_result = ArchitectAgent().run(ctx)
    ctx.store.apply_patch("architect", arch_result.patch)
    # 手工注册一个语法错误的 pipeline 脚本，模拟执行失败。
    art_lib.register_text(
        "ART1", "code", "artifacts/code/demo_pipeline.py", "def broken(:\n", "test", ctx.run_dir
    )
    from gradswarm.core.schema import Artifact
    ctx.project.design.artifacts.append(
        Artifact(id="ART1", kind="code", path="artifacts/code/demo_pipeline.py",
                 produced_by="test", sha256="", bytes=0)
    )

    result = RunnerAgent().run(ctx)
    ctx.store.apply_patch("runner", result.patch)
    project = ctx.project

    assert project.design.runs[0].exit_code != 0
    experiment = project.design.experiments[0]
    assert experiment.status == "failed"
    assert experiment.conclusion is None
    for metric in project.design.metrics:
        assert metric.value is None
        assert metric.evidence is None
        assert "TODO-待填" in metric.method
    assert result.issues
