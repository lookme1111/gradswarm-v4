"""从 gradswarm.core.schema 生成 JSON Schema（唯一真源是 pydantic 模型）。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gradswarm.core.schema import Project  # noqa: E402

out = ROOT / "schemas" / "project.schema.json"
out.write_text(json.dumps(Project.model_json_schema(), ensure_ascii=False, indent=2), encoding="utf-8")
print(f"wrote {out} ({out.stat().st_size} bytes)")
