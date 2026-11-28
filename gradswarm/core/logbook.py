"""运行日志：人类可读的 ``logs/<stage>.log`` + 机器可读的 ``logs/events.jsonl``。

追加写即可，线程安全（一把锁保护两个文件句柄）。事件一行一个 JSON，
字段含 ``ts/stage/event`` 及其余任意附加字段。
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class Logbook:
    """向运行目录的 ``logs/`` 下追加日志。"""

    def __init__(self, run_dir: Path):
        self.run_dir = Path(run_dir)
        self.logs_dir = self.run_dir / "logs"
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ write
    def log(self, stage: str, event: str, **fields: Any) -> None:
        """追加一条事件到 ``<stage>.log`` 与 ``events.jsonl``。"""
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        record: dict[str, Any] = {"ts": ts, "stage": stage, "event": event, **fields}
        with self._lock:
            # 人类可读：单行带时间戳，附加字段以 key=value 展开
            extra = " ".join(f"{k}={v}" for k, v in fields.items())
            line = f"[{ts}] {stage} {event}" + (f"  {extra}" if extra else "") + "\n"
            (self.logs_dir / f"{stage}.log").open("a", encoding="utf-8").write(line)
            json_line = json.dumps(record, ensure_ascii=False)
            (self.logs_dir / "events.jsonl").open("a", encoding="utf-8").write(json_line + "\n")

    # ------------------------------------------------------------------ read
    def stage_text(self, stage: str) -> str:
        """读取某 stage 的人类可读日志；文件不存在返回空串。"""
        path = self.logs_dir / f"{stage}.log"
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8")
