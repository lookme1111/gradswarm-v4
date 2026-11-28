import { useEffect, useRef } from "react";
import { toast } from "sonner";
import { Copy } from "lucide-react";
import { useRun } from "@/lib/store";
import type { LogLine } from "@/types";

const LEVEL_STYLE: Record<LogLine["level"], { prefix: string; cls: string }> = {
  cmd: { prefix: "$ ", cls: "text-track-design" },
  ok: { prefix: "✓ ", cls: "text-success" },
  warn: { prefix: "! ", cls: "text-warning" },
  err: { prefix: "✗ ", cls: "text-destructive" },
  info: { prefix: "· ", cls: "text-muted-foreground" },
};

export function TerminalLog() {
  const { logs, phase, elapsedMs } = useRun();
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [logs]);

  const copyLogs = async () => {
    const text = logs.map((l) => `[${l.time}] ${l.text}`).join("\n");
    try {
      await navigator.clipboard.writeText(text);
      toast.success("日志已复制");
    } catch {
      toast.error("复制失败，请手动选择文本");
    }
  };

  return (
    <section className="scanlines hairline bg-card flex min-h-0 flex-1 flex-col text-foreground">
      <header className="relative z-10 flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-border px-4 py-2">
        <span className="label-tag">RUNTIME LOG</span>
        <span className="font-mono text-xs text-muted-foreground">{logs.length} 行</span>
        <span className="font-mono text-xs text-muted-foreground">{(elapsedMs / 1000).toFixed(1)}s</span>
        <button
          type="button"
          onClick={copyLogs}
          disabled={logs.length === 0}
          className="ml-auto inline-flex items-center gap-1.5 border border-border px-2.5 py-1 font-mono text-xs text-muted-foreground transition-colors hover:border-track-design hover:text-track-design disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:border-border disabled:hover:text-muted-foreground"
        >
          <Copy className="h-3.5 w-3.5" aria-hidden />
          复制
        </button>
      </header>

      <div
        ref={scrollRef}
        className="relative z-10 min-h-0 flex-1 overflow-y-auto px-4 py-3 font-mono text-xs leading-relaxed max-h-[320px] lg:max-h-none"
      >
        {logs.length === 0 ? (
          <div className="flex min-h-[150px] items-center justify-center text-center text-muted-foreground">
            等待运行…日志将实时输出 stdout / 退出码 / 闸门结果
          </div>
        ) : (
          <div className="space-y-0.5">
            {logs.map((l) => {
              const s = LEVEL_STYLE[l.level];
              return (
                <div key={l.id} className="flex gap-2 whitespace-pre-wrap break-words">
                  <span className="shrink-0 text-muted-foreground/60">{l.time}</span>
                  <span className={s.cls}>
                    {s.prefix}
                    {l.text}
                  </span>
                </div>
              );
            })}
            {phase === "running" && (
              <span className="animate-blink text-track-design">▋</span>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
