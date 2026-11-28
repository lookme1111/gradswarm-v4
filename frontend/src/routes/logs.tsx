import { useCallback, useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { RefreshCw, TerminalSquare } from "lucide-react";
import { Shell } from "@/components/Shell";
import { listTasks, type TaskSnapshot } from "@/lib/api";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/logs")({ component: LogsPage });

const STATUS: Record<string, string> = {
  running: "text-warning border-warning",
  done: "text-success border-success",
  error: "text-destructive border-destructive",
};

function LogsPage() {
  const [tasks, setTasks] = useState<TaskSnapshot[]>([]);
  const [error, setError] = useState("");
  const [openId, setOpenId] = useState<string>("");

  const load = useCallback(async () => {
    try {
      const r = await listTasks();
      setTasks(r.tasks);
      if (!openId && r.tasks.length) setOpenId(r.tasks[0].id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [openId]);

  useEffect(() => {
    void load();
    const t = setInterval(() => void load(), 3000);
    return () => clearInterval(t);
  }, [load]);

  const current = tasks.find((t) => t.id === openId) ?? tasks[0];

  return (
    <Shell>
      <div className="mx-auto w-full max-w-5xl px-4 py-6 sm:px-6">
        <header className="mb-4 flex flex-wrap items-end gap-3">
          <div>
            <p className="label-tag mb-1">logs · 运行日志</p>
            <h1 className="font-display text-xl font-bold tracking-tight text-foreground">任务与 stdout</h1>
            <p className="mt-1.5 text-sm text-muted-foreground">
              每次点击「运行」都会起一个受管子进程，这里是它的完整输出；日志每 3 秒自动刷新。
            </p>
          </div>
          <button type="button" onClick={() => void load()}
            className="ml-auto inline-flex items-center gap-1.5 border border-border px-2.5 py-1.5 font-mono text-xs text-muted-foreground hover:text-foreground">
            <RefreshCw className="h-3.5 w-3.5" /> 刷新
          </button>
        </header>

        {error && <p className="font-mono text-xs text-destructive">{error}</p>}

        <div className="grid grid-cols-1 gap-3 lg:grid-cols-[16rem_1fr]">
          <div className="space-y-1.5">
            {tasks.length === 0 && (
              <p className="hairline bg-card p-4 font-mono text-xs text-muted-foreground">还没有任务，去仪表盘点一次运行。</p>
            )}
            {tasks.map((t) => (
              <button key={t.id} type="button" onClick={() => setOpenId(t.id)}
                className={cn("hairline w-full bg-card p-2.5 text-left transition-colors",
                  (current?.id === t.id) && "border-track-design/60 bg-track-design/5")}>
                <div className="flex items-center gap-2">
                  <TerminalSquare className="h-3.5 w-3.5 text-muted-foreground" />
                  <span className="truncate font-mono text-xs text-foreground">{t.title || t.id}</span>
                  <span className={cn("ml-auto border px-1 font-mono text-[0.55rem]", STATUS[t.status] ?? "border-border")}>
                    {t.status}
                  </span>
                </div>
                <p className="mt-1 font-mono text-[0.6rem] text-muted-foreground">
                  {t.id} · {t.output.length} 行 · exit {t.returncode ?? "—"}
                </p>
              </button>
            ))}
          </div>

          <div className="hairline min-h-[18rem] bg-card">
            {current ? (
              <>
                <div className="flex items-center gap-2 border-b border-border px-3 py-2">
                  <span className="label-tag">stdout</span>
                  <span className="font-mono text-[0.65rem] text-muted-foreground">{current.title}</span>
                  <span className={cn("ml-auto border px-1 font-mono text-[0.55rem]", STATUS[current.status] ?? "")}>
                    {current.status}
                  </span>
                </div>
                <pre className="max-h-[60vh] overflow-auto p-3 font-mono text-[0.68rem] leading-relaxed text-muted-foreground">
{current.output.length ? current.output.map((l) => l.line).join("\n") : "（没有输出）"}
                </pre>
              </>
            ) : (
              <p className="p-4 font-mono text-xs text-muted-foreground">选一个任务查看输出</p>
            )}
          </div>
        </div>
      </div>
    </Shell>
  );
}
