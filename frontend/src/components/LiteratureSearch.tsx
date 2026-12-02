import { useState } from "react";
import { toast } from "sonner";
import { Search, Loader2, Database, Library } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useRun } from "@/lib/store";
import { literatureSave, literatureSearch, type LiteratureItem } from "@/lib/api";

export function LiteratureSearch() {
  const { liveRunId, config } = useRun();
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState<LiteratureItem[]>([]);
  const [error, setError] = useState("");
  const [sourceErrors, setSourceErrors] = useState("");
  const [saving, setSaving] = useState(false);

  const search = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    setSourceErrors("");
    setResults([]);
    try {
      const r = await literatureSearch(query.trim(), "crossref,arxiv,semantic_scholar", 8);
      setResults(r.results ?? []);
      const errs = Object.entries(r.errors ?? {});
      if (errs.length) setSourceErrors(errs.map(([k, v]) => `${k}: ${v}`).join("；"));
      if (!(r.results ?? []).length) {
        setError("未检索到结果；可能是当前网络被限流，建议稍后重试，或改用英文技术词（如 RISC-V pipeline / DDS Verilog）");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  };

  const save = async () => {
    if (!liveRunId) {
      toast.warning("当前无 live 运行目录；请先通过选题向导生成并运行，才能把文献落库到 thesis.citations");
      return;
    }
    setSaving(true);
    try {
      await literatureSave({ query: query.trim(), sources: "crossref", limit: 8, run_id: liveRunId });
      toast.success("已落库到 thesis.citations（verified_by=crossref）");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") search(); }}
            placeholder="检索真实论文（建议英文技术词，如 RISC-V pipeline processor）"
            className="pl-8 font-mono"
          />
        </div>
        <Button onClick={search} disabled={loading}>
          {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
          检索
        </Button>
        {results.length > 0 && (
          <Button variant="outline" onClick={save} disabled={saving || config.tier === "mock"}>
            <Database className="h-4 w-4" /> {saving ? "落库中…" : "落库"}
          </Button>
        )}
      </div>

      {loading && (
        <p className="hairline bg-card p-3 font-mono text-xs text-muted-foreground">
          <Loader2 className="mr-1 inline h-3.5 w-3.5 animate-spin" />
          正在并行检索 Crossref / arXiv / Semantic Scholar，约 8-10 秒返回，请勿重复点击…
        </p>
      )}

      {config.tier === "mock" && (
        <p className="font-mono text-xs text-muted-foreground">
          当前为 mock 档（离线演示），检索走真实源但落库需 live 运行目录。
        </p>
      )}

      {sourceErrors && (
        <p className="font-mono text-xs text-muted-foreground">部分来源未取回：{sourceErrors}</p>
      )}

      {error && <p className="hairline bg-card p-3 font-mono text-xs text-warning">{error}</p>}

      {results.length > 0 && (
        <div className="space-y-2">
          {results.map((r, i) => (
            <div key={i} className="hairline bg-card p-3">
              <div className="flex items-start gap-2">
                <Library className="mt-0.5 h-4 w-4 shrink-0 text-track-thesis" />
                <div className="min-w-0 flex-1">
                  <p className="text-sm text-foreground">{r.title}</p>
                  <p className="mt-0.5 font-mono text-xs text-muted-foreground">
                    {(r.authors ?? []).slice(0, 3).join(", ")}{(r.authors ?? []).length > 3 ? " et al." : ""}
                    {" · "}{r.year ?? "—"}{" · "}{r.venue || "—"}
                  </p>
                  {r.doi && (
                    <p className="mt-0.5 font-mono text-xs text-track-design break-all">DOI: {r.doi}</p>
                  )}
                  {r.verified_by && r.verified_by !== "none" && (
                    <p className="mt-0.5 font-mono text-xs text-success">verified_by: {r.verified_by}</p>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
