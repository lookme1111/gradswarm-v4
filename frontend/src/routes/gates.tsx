import { useCallback, useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { ShieldCheck, ShieldAlert } from "lucide-react";
import { Shell } from "@/components/Shell";
import { getRun, listRuns } from "@/lib/api";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/gates")({ component: GatesPage });

/** 八道闸门的口径：与 gradswarm/gates 的实现同名，前端只做解释与状态展示。 */
const GATE_SPEC = [
  { id: "scope", name: "选题齐备", rule: "题目、目标、约束、数据源字段齐全，范围内外非空" },
  { id: "survey", name: "调研充分", rule: "至少 2 条技术路线，且有可对比的指标口径" },
  { id: "architect", name: "架构可用", rule: "模块、接口、指标、实验计划齐全，模块 id 唯一" },
  { id: "builder", name: "产物落地", rule: "至少 1 个 code/config 产物，路径存在且非空" },
  { id: "runner", name: "实验跑通", rule: "至少 1 次运行 exit=0，关键指标有真实数值" },
  { id: "writer", name: "章节要点", rule: "摘要、章节、论断齐全，论断必须挂 claim" },
  { id: "reviewer", name: "自审无阻塞", rule: "review 的 blocker 为 0，其余为建议项" },
  { id: "defender", name: "答辩题量", rule: "答辩问题 ≥ 10 条，覆盖实现、指标与边界" },
];

type Gate = { status?: string; issues?: unknown; rounds?: number };

/** 后端的 issues 可能是数组/对象，空数组也不该渲染出一行空的“问题：”。 */
function issueText(v: unknown): string {
  if (!v) return "";
  if (typeof v === "string") return v;
  if (Array.isArray(v)) return v.map((x) => (typeof x === "string" ? x : JSON.stringify(x))).join("；");
  if (typeof v === "object") {
    const rec = v as Record<string, unknown>;
    return String(rec.message ?? rec.issue ?? rec.reason ?? JSON.stringify(rec));
  }
  return String(v);
}

function GatesPage() {
  const [gates, setGates] = useState<Record<string, Gate>>({});
  const [runId, setRunId] = useState("");
  const [allRuns, setAllRuns] = useState<Array<{ run_id: string; mtime?: number; mode?: string; gates?: Record<string, string> }>>([]);
  const [error, setError] = useState("");

  const loadGates = useCallback(async (id: string) => {
    setRunId(id);
    try {
      const p = (await getRun(id)) as Record<string, any>;
      setGates((p?.meta?.gates ?? {}) as Record<string, Gate>);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  const load = useCallback(async () => {
    try {
      const res = await listRuns();
      const list = res.runs.filter((r) => r.has_project);
      if (!list.length) { setError("还没有运行记录"); return; }
      // 优先展示跑得最完整的那次（通过的闸门最多），其次按时间
      const best = [...list].sort((a, b) => {
        const pass = (r: typeof a) => Object.values(r.gates ?? {}).filter((v) => v === "pass").length;
        return pass(b) - pass(a) || (b.mtime ?? 0) - (a.mtime ?? 0);
      })[0];
      setAllRuns(list);
      await loadGates(best.run_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [loadGates]);

  useEffect(() => { void load(); }, [load]);

  return (
    <Shell>
      <div className="mx-auto w-full max-w-5xl px-4 py-6 sm:px-6">
        <header className="mb-4">
          <p className="label-tag mb-1">gates · 拦截规则</p>
          <h1 className="font-display text-xl font-bold tracking-tight text-foreground">八道闸门与判定口径</h1>
          <p className="mt-1.5 text-sm text-muted-foreground">
            任一闸门不通过就不进入下一阶段，编排器最多回退三轮；这里展示的是所选运行的实际状态。
          </p>
          {allRuns.length > 0 && (
            <div className="mt-2 flex items-center gap-2">
              <select
                value={runId}
                onChange={(e) => void loadGates(e.target.value)}
                className="border border-border bg-background px-1.5 py-0.5 font-mono text-[0.65rem] text-foreground outline-none"
              >
                {allRuns.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.run_id} · {r.mode ?? "?"} · 闸门 {Object.values(r.gates ?? {}).filter((v) => v === "pass").length}/8
                  </option>
                ))}
              </select>
              {error && <span className="font-mono text-xs text-destructive">{error}</span>}
            </div>
          )}
        </header>

        <div className="space-y-2">
          {GATE_SPEC.map((g, i) => {
            const st = gates[g.id]?.status;
            const state = st === "pass"
              ? { cls: "border-success/50 text-success", icon: <ShieldCheck className="h-4 w-4" />, label: "通过" }
              : st
                ? { cls: "border-destructive/50 text-destructive", icon: <ShieldAlert className="h-4 w-4" />, label: "拦截" }
                : { cls: "border-border text-muted-foreground", icon: <ShieldAlert className="h-4 w-4" />, label: "未运行" };
            return (
              <div key={g.id} className={cn("hairline flex items-start gap-3 bg-card p-3.5", state.cls)}>
                <span className="flex h-7 w-7 shrink-0 items-center justify-center border border-border font-mono text-[0.65rem] text-foreground">
                  g{i + 1}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-mono text-sm font-bold text-foreground">{g.name}</p>
                    <span className="font-mono text-[0.6rem] text-muted-foreground">{g.id}</span>
                    {gates[g.id]?.rounds ? (
                      <span className="font-mono text-[0.6rem] text-warning">回退 {gates[g.id]?.rounds} 轮</span>
                    ) : null}
                    <span className={cn("ml-auto inline-flex items-center gap-1 font-mono text-[0.65rem]", state.cls)}>
                      {state.icon}{state.label}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">{g.rule}</p>
                  {issueText(gates[g.id]?.issues) && (
                    <p className="mt-1 font-mono text-[0.65rem] text-destructive">问题：{issueText(gates[g.id]?.issues)}</p>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </Shell>
  );
}
