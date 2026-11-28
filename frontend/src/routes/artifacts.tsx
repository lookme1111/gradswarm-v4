import { useCallback, useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { Download, FileCode2, FileText, RefreshCw, Image as ImageIcon, Database } from "lucide-react";
import { Shell } from "@/components/Shell";
import { getRun, listRuns, fileUrl } from "@/lib/api";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/artifacts")({ component: ArtifactsPage });

type Artifact = { id: string; kind?: string; path: string; bytes?: number; produced_by?: string; sha256?: string };
type RunRow = { run_id: string; mtime?: number; mode?: string; artifacts?: unknown[] };

const KIND_ICON: Record<string, React.ReactNode> = {
  code: <FileCode2 className="h-3.5 w-3.5" />,
  doc: <FileText className="h-3.5 w-3.5" />,
  image: <ImageIcon className="h-3.5 w-3.5" />,
  screenshot: <ImageIcon className="h-3.5 w-3.5" />,
  data: <Database className="h-3.5 w-3.5" />,
  dataset: <Database className="h-3.5 w-3.5" />,
  log: <FileText className="h-3.5 w-3.5" />,
};

function ArtifactsPage() {
  const [runs, setRuns] = useState<RunRow[]>([]);
  const [runId, setRunId] = useState("");
  const [items, setItems] = useState<Artifact[]>([]);
  const [error, setError] = useState("");

  const loadRun = useCallback(async (id: string) => {
    setRunId(id);
    try {
      const p = (await getRun(id)) as Record<string, any>;
      setItems(((p?.design?.artifacts ?? []) as Artifact[]));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  const load = useCallback(async () => {
    try {
      const r = await listRuns();
      const list = r.runs.filter((x) => x.has_project);
      setRuns(list);
      if (!list.length) { setError("还没有运行记录"); return; }
      const best = [...list].sort((a, b) =>
        (((b.artifacts as unknown[])?.length ?? 0) > 0 ? 1 : 0) - (((a.artifacts as unknown[])?.length ?? 0) > 0 ? 1 : 0) ||
        (b.mtime ?? 0) - (a.mtime ?? 0))[0];
      await loadRun(best.run_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [loadRun]);

  useEffect(() => { void load(); }, [load]);

  const total = items.reduce((s, a) => s + Number(a.bytes ?? 0), 0);
  const kinds = Array.from(new Set(items.map((a) => a.kind || "other")));

  return (
    <Shell>
      <div className="mx-auto w-full max-w-5xl px-4 py-6 sm:px-6">
        <header className="mb-5 flex flex-wrap items-end gap-3">
          <div>
            <p className="label-tag mb-1">artifacts · 产物中心</p>
            <h1 className="font-display text-xl font-bold tracking-tight text-foreground">每次运行的落地文件</h1>
            <p className="mt-1.5 text-sm text-muted-foreground">
              代码、图表、论文与截图都存在 <code className="font-mono text-xs">runs/&lt;run&gt;/artifacts/</code>，
              带 sha256 便于论文里引用和复现；点文件名直接预览或下载。
            </p>
          </div>
          <button type="button" onClick={() => void load()}
            className="ml-auto inline-flex items-center gap-1.5 border border-border px-2.5 py-1.5 font-mono text-xs text-muted-foreground hover:text-foreground">
            <RefreshCw className="h-3.5 w-3.5" /> 刷新
          </button>
        </header>

        {error && <p className="mb-3 font-mono text-xs text-destructive">{error}</p>}

        {runs.length > 0 && (
          <div className="hairline mb-3 flex flex-wrap items-center gap-2 bg-card px-3 py-2">
            <span className="label-tag">run</span>
            <select value={runId} onChange={(e) => void loadRun(e.target.value)}
              className="border border-border bg-background px-1.5 py-0.5 font-mono text-[0.65rem] text-foreground outline-none">
              {runs.map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  {r.run_id} · {r.mode ?? "?"} · {(r.artifacts as unknown[])?.length ?? 0} 个产物
                </option>
              ))}
            </select>
            <span className="ml-auto font-mono text-[0.65rem] text-muted-foreground">
              共 {items.length} 个 · {(total / 1024).toFixed(1)} KB · {kinds.join(" / ") || "空"}
            </span>
          </div>
        )}

        <div className="space-y-1.5">
          {items.length === 0 && (
            <p className="hairline bg-card p-4 font-mono text-xs text-muted-foreground">这次运行没有登记产物。</p>
          )}
          {items.map((a) => (
            <a key={a.id} href={fileUrl(runId, a.path)} target="_blank" rel="noreferrer"
              className="hairline group flex flex-wrap items-center gap-x-3 gap-y-1 bg-card px-3.5 py-2.5 hover:border-track-design/60">
              <span className="flex h-6 w-6 items-center justify-center border border-border text-muted-foreground">
                {KIND_ICON[a.kind ?? ""] ?? <Download className="h-3.5 w-3.5" />}
              </span>
              <span className="label-tag">{a.id}</span>
              <span className="min-w-0 flex-1 truncate font-mono text-xs text-foreground group-hover:text-track-design">
                {a.path}
              </span>
              <span className={cn("border px-1 font-mono text-[0.55rem]",
                a.kind === "code" ? "border-track-design/50 text-track-design" : "border-border text-muted-foreground")}>
                {a.kind ?? "other"}
              </span>
              <span className="font-mono text-[0.6rem] text-muted-foreground">
                {Math.round(Number(a.bytes ?? 0) / 1024)}KB · {a.produced_by ?? "?"}
              </span>
              <span className="font-mono text-[0.55rem] text-muted-foreground">{(a.sha256 ?? "").slice(0, 8)}</span>
            </a>
          ))}
        </div>
      </div>
    </Shell>
  );
}
