"""CLI 骨架测试（A4 文件域）。

覆盖：--help 全命令、doctor、缺 run-dir 报错、--mock 解析、init topic 失败提示、
未就绪模块不崩堆栈。core/agents/render/verify 落地后，编排类用例在集成轮补端到端。
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gradswarm.cli import build_parser, main  # noqa: E402

COMMANDS = [
    "init", "plan", "build", "run", "write", "review",
    "defend", "all", "export", "verify", "status", "doctor",
]

EXAMPLE_PROJECT = ROOT / "schemas" / "examples" / "project.example.json"


def _module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _make_run_dir(tmp_path: Path) -> Path:
    run_dir = tmp_path / "demo"
    run_dir.mkdir(parents=True)
    shutil.copy(EXAMPLE_PROJECT, run_dir / "project.json")
    return run_dir


# --------------------------------------------------------------------------- #
# help
# --------------------------------------------------------------------------- #
def test_global_help():
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0


@pytest.mark.parametrize("cmd", COMMANDS)
def test_subcommand_help(cmd):
    with pytest.raises(SystemExit) as exc:
        main([cmd, "--help"])
    assert exc.value.code == 0


def test_parser_registers_all_commands():
    parser = build_parser()
    choices = set(parser._subparsers._group_actions[0].choices.keys())
    for cmd in COMMANDS:
        assert cmd in choices


# --------------------------------------------------------------------------- #
# doctor / status
# --------------------------------------------------------------------------- #
def test_doctor_ok(capsys):
    code = main(["doctor"])
    out = capsys.readouterr().out
    assert code == 0
    assert "可以跑 mock" in out


def test_status_missing_run_dir(capsys, tmp_path):
    missing = tmp_path / "no_such_run"
    code = main(["status", "--run-dir", str(missing)])
    err = capsys.readouterr().err
    assert code == 2
    assert "project.json" in err
    assert "init" in err


def test_status_with_example_project(capsys, tmp_path):
    run_dir = _make_run_dir(tmp_path)
    code = main(["status", "--run-dir", str(run_dir), "--json"])
    out = capsys.readouterr().out
    assert code == 0
    summary = json.loads(out)
    assert summary["run_dir"] == str(run_dir)
    assert "counts" in summary
    assert summary["counts"]["requirements"] == 3


# --------------------------------------------------------------------------- #
# 参数解析
# --------------------------------------------------------------------------- #
def test_mock_flag_parsed():
    args = build_parser().parse_args(["all", "--mock", "--run-dir", "runs/demo"])
    assert args.command == "all"
    assert args.mock is True
    assert args.run_dir == "runs/demo"


def test_offline_flag_parsed():
    args = build_parser().parse_args(["verify", "--offline"])
    assert args.command == "verify"
    assert args.offline is True


def test_init_defaults():
    args = build_parser().parse_args(["init"])
    assert args.command == "init"
    assert args.mode == "mock"
    assert args.seed == 42
    assert args.topic.endswith("demo_airq.yaml")


# --------------------------------------------------------------------------- #
# 未就绪模块：退出码 2 + 清晰提示，不抛裸堆栈
# --------------------------------------------------------------------------- #
@pytest.mark.skipif(
    _module_available("gradswarm.core.orchestrator"),
    reason="orchestrator 已落地，编排路径由集成轮端到端测试覆盖",
)
def test_pipeline_missing_module_message(capsys, tmp_path):
    run_dir = _make_run_dir(tmp_path)
    code = main(["all", "--run-dir", str(run_dir), "--mock"])
    err = capsys.readouterr().err
    assert code == 2
    assert "尚未就绪" in err


@pytest.mark.skipif(
    _module_available("gradswarm.core.config"),
    reason="config 已落地，topic 加载校验由集成轮覆盖",
)
def test_init_topic_load_fallback_message(capsys, tmp_path):
    code = main(["init", "--topic", str(tmp_path / "no_topic.yaml"),
                 "--run-dir", str(tmp_path / "run")])
    err = capsys.readouterr().err
    assert code == 2


# --------------------------------------------------------------------------- #
# PDF 编译辅助
# --------------------------------------------------------------------------- #
def test_pdf_page_count_from_log(tmp_path):
    from gradswarm.cli import _pdf_page_count

    log = tmp_path / "thesis.log"
    log.write_text("Output written on thesis.pdf (7 pages, 12345 bytes).\n", encoding="utf-8")
    pages = _pdf_page_count(tmp_path / "thesis.pdf", log)
    assert pages == 7


def test_compile_pdf_skipped_without_xelatex(monkeypatch, tmp_path):
    from gradswarm import cli

    monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    tex = tmp_path / "thesis.tex"
    tex.write_text("\\end{document}", encoding="utf-8")
    pdf, pages, _tail, skipped = cli._compile_pdf(tex)
    assert skipped is True
    assert pdf is None
    assert pages is None
