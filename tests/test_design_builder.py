"""Builder agent offline tests: generated code must exist, compile and be stdlib-only."""
from pathlib import Path

from gradswarm.agents.design.architect import ArchitectAgent
from gradswarm.agents.design.builder import BuilderAgent
from gradswarm.core.schema import Artifact
from gradswarm.exec import artifacts as art_lib


def _run_builder(ctx):
    ArchitectAgent().run(ctx)
    return BuilderAgent().run(ctx)


def test_builder_produces_compilable_code(ctx):
    result = _run_builder(ctx)

    assert result.issues == [], result.issues
    code_arts = [a for a in result.patch["design"]["artifacts"] if a["kind"] == "code"]
    assert code_arts, "至少一个 code 产物"

    issues = art_lib.validate_code_artifacts(
        [Artifact(**a) for a in code_arts],
        ctx.run_dir,
    )
    assert issues == [], issues

    pipeline = next(ctx.run_dir.glob("artifacts/code/*_pipeline.py"))
    assert pipeline.exists()
    source = pipeline.read_text(encoding="utf-8")
    assert "合成演示数据" in source
    assert 'UNIT = "AQI"' in source
    assert '"data": "synthetic"' in source
    assert '"unit": UNIT' in source
    for forbidden in ("numpy", "pandas", "sklearn", "torch", "tensorflow"):
        assert forbidden not in source, f"不得引入第三方库 {forbidden}"


def test_builder_registers_readme_and_artifacts(ctx):
    result = _run_builder(ctx)
    ctx.store.apply_patch("builder", result.patch)

    readme = ctx.run_dir / "artifacts" / "code" / "README.md"
    assert readme.exists()
    assert "python3" in readme.read_text(encoding="utf-8")

    arts = ctx.project.design.artifacts
    assert any(a.kind == "code" for a in arts)
    assert any(a.kind == "doc" for a in arts)
    for art in arts:
        assert art.sha256 and art.bytes > 0
        assert (ctx.run_dir / art.path).exists()


def test_builder_deterministic(ctx):
    first = BuilderAgent().mock_output(ctx)
    second = BuilderAgent().mock_output(ctx)
    # 去掉时间戳后内容应一致
    for bundle in (first, second):
        for art in bundle["design"]["artifacts"]:
            art.pop("created_at", None)
    assert first == second
