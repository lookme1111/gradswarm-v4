"""Architect agent offline tests."""
from gradswarm.agents.design.architect import ArchitectAgent


def test_architect_patch_shape(ctx):
    agent = ArchitectAgent()
    result = agent.run(ctx)

    assert result.issues == [], result.issues
    design = result.patch["design"]
    arch = design["architecture"]

    assert len(arch["modules"]) >= 4
    for mod in arch["modules"]:
        assert mod["interfaces"], mod["id"]

    assert len(design["interfaces"]) >= 3
    assert [i["id"] for i in design["interfaces"]] == [
        f"IF{i}" for i in range(1, len(design["interfaces"]) + 1)
    ]

    assert len(arch["tech_stack"]) >= 2
    for stack in arch["tech_stack"]:
        assert stack["reason"]
        assert float(stack["cost_cny"]) == 0

    assert len(arch["milestones"]) >= 3

    metrics = design["metrics"]
    assert len(metrics) >= 2
    assert [m["name"] for m in metrics] == ["MAE", "RMSE"]
    for metric in metrics:
        assert metric["method"]
        assert metric["unit"] == "AQI"
        assert metric["unit"] != "与目标取值同量纲"
        assert "合成演示数据" in metric["method"]
        assert metric["value"] is None

    for mod in arch["modules"]:
        assert not mod["name"].endswith("模块")
        assert not mod["responsibility"].startswith("负责")
        assert "围绕" not in mod["responsibility"]

    experiments = design["experiments"]
    assert len(experiments) >= 1
    metric_ids = {m["id"] for m in metrics}
    assert set(experiments[0]["metrics"]).issubset(metric_ids)


def test_architect_applies_to_store(ctx):
    result = ArchitectAgent().run(ctx)
    ctx.store.apply_patch("architect", result.patch)

    project = ctx.project
    assert len(project.design.architecture.modules) >= 4
    assert len(project.design.metrics) >= 2
    assert project.design.experiments[0].status == "planned"


def test_architect_deterministic(ctx):
    first = ArchitectAgent().mock_output(ctx)
    second = ArchitectAgent().mock_output(ctx)
    assert first == second


def test_architect_unit_fallback_without_evaluation(tmp_path):
    from gradswarm.agents.base import Context
    from gradswarm.core.schema import Project, RunMeta, TopicCfg
    from tests.conftest import FakeLogbook, FakeRouter, FakeStore

    topic = TopicCfg(id="demo_plain", title="通用演示题目", keywords=["通用"])
    project = Project(run=RunMeta(id="demo", mode="mock", seed=42), topic=topic)
    store = FakeStore(project, tmp_path)
    ctx = Context(store=store, router=FakeRouter(), profile={},
                  run_dir=tmp_path, logbook=FakeLogbook(), sandbox=None)

    patch = ArchitectAgent().mock_output(ctx)
    for metric in patch["design"]["metrics"]:
        assert metric["unit"] == "指标值"
