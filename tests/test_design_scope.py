"""Scope agent offline tests."""
from gradswarm.agents.design.scope import ScopeAgent


def test_scope_patch_shape(ctx):
    agent = ScopeAgent()
    result = agent.run(ctx)

    assert result.issues == [], result.issues
    patch = result.patch
    reqs = patch["requirements"]
    scope = patch["design"]["scope"]

    assert len(reqs) >= 4
    assert any(r["type"] == "functional" for r in reqs)
    assert any(r["type"] == "nonfunctional" for r in reqs)
    assert [r["id"] for r in reqs] == [f"R{i}" for i in range(1, len(reqs) + 1)]

    assert len(scope["in_scope"]) >= 3
    assert len(scope["out_of_scope"]) >= 2
    assert len(scope["deliverables"]) >= 2
    assert len(scope["risks"]) >= 2
    for risk in scope["risks"]:
        assert risk["mitigation"]


def test_scope_applies_to_store(ctx):
    agent = ScopeAgent()
    result = agent.run(ctx)
    ctx.store.apply_patch("scope", result.patch)

    project = ctx.project
    assert len(project.requirements) >= 4
    assert len(project.design.scope.in_scope) >= 3
    assert all(risk.mitigation for risk in project.design.scope.risks)


def test_scope_deterministic(ctx):
    first = ScopeAgent().mock_output(ctx)
    second = ScopeAgent().mock_output(ctx)
    assert first == second
