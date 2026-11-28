import { useCallback, useEffect, useState } from "react";
import { Link } from "@tanstack/react-router";
import {
  ArrowDown, Circle, FileText, FolderTree, PlayCircle, ShieldCheck,
  Sparkles, Target, Layers, FlaskConical,
} from "lucide-react";
import { getRun, listRuns, fileUrl } from "@/lib/api";
import { cn } from "@/lib/utils";

type AnyRec = Record<string, any>;

/** 数据里可能有 dict / 数组（如 tech_stack 是 {layer, choice, reason}），直接塞进 JSX 会炸。 */
function text(v: unknown): string {
  if (v === null || v === undefined) return "";
  if (typeof v === "string" || typeof v === "number" || typeof v === "boolean") return String(v);
  if (Array.isArray(v)) return v.map(text).join("、");
  if (typeof v === "object") {
    const rec = v as AnyRec;
    if (rec.layer && rec.choice) return `${rec.layer} · ${rec.choice}`;
    return Object.values(rec).slice(0, 3).map(text).filter(Boolean).join(" / ");
  }
  return String(v);
}

const LEGEND = [
  { label: "起点", cls: "border-track-thesis/60 text-track-thesis" },
  { label: "目标", cls: "border-track-design/60 text-track-design" },
  { label: "意图", cls: "border-accent/60 text-accent" },
  { label: "事实", cls: "border-success/60 text-success" },
  { label: "证据", cls: "border-warning/60 text-warning" },
];

function Chip({ children, cls }: { children: React.ReactNode; cls?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 border px-1.5 py-0.5 font-mono text-[0.6rem]",
      cls ?? "border-border text-muted-foreground")}>
      {children}
    </span>
  );
}

function NodeCard({
  kind, title, sub, icon, tone = "design", children,
}: {
  kind: string;
  title: string;
  sub?: string;
  icon: React.ReactNode;
  tone?: "design" | "thesis" | "fact" | "evidence";
  children?: React.ReactNode;
}) {
  const toneCls = {
    design: "border-track-design/50",
    thesis: "border-track-thesis/50",
    fact: "border-success/40",
    evidence: "border-warning/40",
  }[tone];
  return (
    <div className={cn("relative w-full border bg-card p-3.5 shadow-sm", toneCls)}>
      <div className="flex items-start gap-2.5">
        <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center border border-border text-muted-foreground">
          {icon}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <Chip cls="border-border text-foreground">{kind}</Chip>
            <p className="truncate font-mono text-sm font-bold text-foreground">{title}</p>
          </div>
          {sub && <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{sub}</p>}
          {children}
        </div>
      </div>
    </div>
  );
}

function Connector({ label }: { label: string }) {
  return (
    <div className="flex flex-col items-center py-0.5">
      <span className="h-2.5 w-px bg-border" />
      <span className="inline-flex items-center gap-1 border border-border bg-background px-1.5 py-0.5 font-mono text-[0.55rem] text-muted-foreground">
        <ArrowDown className="h-2.5 w-2.5" /> {label}
      </span>
      <span className="h-2.5 w-px bg-border" />
    </div>
  );
}

export function FlowDiagram() {
  const [runId, setRunId] = useState("");
  const [allRuns, setAllRuns] = useState<AnyRec[]>([]);
  const [project, setProject] = useState<AnyRec | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const pickDefault = (list: AnyRec[]) => {
    // 优先「全程跑通 + 有产物」的那次，同档里取最新；避免永远停在某个旧 run 上
    return [...list].sort((a, b) => {
      const complete = (r: AnyRec) => {
        const gates = Object.keys(r.gates ?? {});
        const pass = Object.values(r.gates ?? {}).filter((g: any) => g?.status === "pass" || g === "pass").length;
        return (gates.length > 0 && pass === gates.length ? 2 : 0) + ((r.artifacts?.length ?? 0) > 0 ? 1 : 0);
      };
      return complete(b) - complete(a) || (b.mtime ?? 0) - (a.mtime ?? 0);
    })[0];
  };

  const loadRun = useCallback(async (id: string) => {
    setLoading(true);
    setError("");
    try {
      setProject((await getRun(id)) as AnyRec);
      setRunId(id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await listRuns();
      const list = res.runs.filter((r) => r.has_project);
      if (!list.length) { setError("还没有可展示的运行，先去仪表盘跑一次全流程"); return; }
      setAllRuns(list);
      const latest = pickDefault(list);
      setRunId(latest.run_id);
      setProject((await getRun(latest.run_id)) as AnyRec);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  if (loading) {
    return <p className="hairline bg-card p-6 text-center font-mono text-xs text-muted-foreground">正在读取最近一次运行的 project.json…</p>;
  }
  if (error || !project) {
    return (
      <div className="hairline space-y-3 bg-card p-6 text-center">
        <p className="font-mono text-xs text-muted-foreground">{error || "没有数据"}</p>
        <Link to="/" className="font-mono text-xs text-track-design underline">去仪表盘跑一次全流程</Link>
      </div>
    );
  }

  const topic = project.topic ?? {};
  const reqs: AnyRec[] = project.requirements ?? [];
  const scope = project.design?.scope ?? {};
  const survey = project.design?.survey ?? {};
  const arch = project.design?.architecture ?? {};
  const metrics: AnyRec[] = project.design?.metrics ?? [];
  const runs: AnyRec[] = project.design?.runs ?? [];
  const experiments: AnyRec[] = project.design?.experiments ?? [];
  const artifacts: AnyRec[] = project.design?.artifacts ?? [];
  const thesis = project.thesis ?? {};
  const gates: AnyRec = project.meta?.gates ?? {};
  const gateCount = Object.keys(gates).length;
  const gatePass = Object.values(gates).filter((g: any) => g?.status === "pass").length;

  return (
    <div className="space-y-3">
      <div className="hairline flex flex-wrap items-center gap-2 bg-card px-3.5 py-2.5">
        <span className="font-mono text-xs text-muted-foreground">过程图</span>
        {allRuns.length > 1 ? (
          <select
            value={runId}
            onChange={(e) => void loadRun(e.target.value)}
            className="border border-border bg-background px-1.5 py-0.5 font-mono text-[0.65rem] text-foreground outline-none"
          >
            {allRuns.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {r.run_id} · {r.mode ?? "?"} · 产物{(r.artifacts?.length ?? 0)}
              </option>
            ))}
          </select>
        ) : (
          <span className="label-tag">run · {runId}</span>
        )}
        <div className="ml-auto flex flex-wrap items-center gap-1.5">
          {LEGEND.map((l) => (
            <Chip key={l.label} cls={l.cls}>{l.label}</Chip>
          ))}
        </div>
        <button type="button" onClick={() => void load()} className="font-mono text-[0.65rem] text-track-design hover:underline">
          刷新
        </button>
      </div>

      <div className="bg-blueprint relative border border-border p-4">
        <div className="mx-auto w-full max-w-3xl space-y-0">
          {/* 起点 */}
          <NodeCard
            kind="起点" title={String(topic.title ?? "未命名题目")}
            sub={`${topic.degree ?? ""} · ${topic.major ?? ""} · 方向 ${topic.domain || "未分类"}`}
            icon={<Sparkles className="h-3.5 w-3.5" />} tone="thesis"
          >
            <div className="mt-2 flex flex-wrap gap-1">
              {(topic.keywords ?? []).slice(0, 6).map((k: unknown, i: number) => <Chip key={i}>{text(k)}</Chip>)}
              {(topic.objectives ?? []).length > 0 && (
                <Chip cls="border-track-thesis/50 text-track-thesis">{topic.objectives.length} 个目标</Chip>
              )}
            </div>
          </NodeCard>

          <Connector label="拆解" />

          {/* 目标 */}
          <NodeCard
            kind="目标" title={`需求 ${reqs.length} 条 · 范围内 ${(scope.in_scope ?? []).length} 项`}
            sub={String(scope.out_of_scope?.length ? `范围外 ${scope.out_of_scope.length} 项，交付物 ${(scope.deliverables ?? []).length} 个` : "尚未产出 scope")}
            icon={<Target className="h-3.5 w-3.5" />}
          >
            <ul className="mt-2 space-y-0.5">
              {reqs.slice(0, 4).map((r) => (
                <li key={r.id} className="truncate font-mono text-[0.65rem] text-muted-foreground">
                  <Chip cls="border-track-design/40 text-track-design">{text(r.type) || "功能"}</Chip>
                  <span className="ml-1">{text(r.text ?? r.title ?? r.id)}</span>
                </li>
              ))}
            </ul>
          </NodeCard>

          <Connector label="调研" />

          {/* 意图 */}
          <NodeCard
            kind="意图" title={`${(survey.approaches ?? []).length} 条技术路线 · ${(survey.gaps ?? []).length} 个空白`}
            sub={String(survey.conclusion ?? "尚未产出调研结论")}
            icon={<Layers className="h-3.5 w-3.5" />}
          >
            <div className="mt-2 space-y-0.5">
              {(survey.approaches ?? []).slice(0, 3).map((a: AnyRec) => (
                <p key={String(a.name)} className="truncate font-mono text-[0.65rem] text-muted-foreground">
                  · {text(a.name)} — {text(a.summary ?? a.notes ?? "")}
                </p>
              ))}
            </div>
          </NodeCard>

          <Connector label="定架构" />

          {/* 架构 */}
          <NodeCard
            kind="事实" title={`${(arch.modules ?? []).length} 个模块 · ${(project.design?.interfaces ?? []).length} 个接口`}
            sub={String(arch.data_flow ?? "")}
            icon={<FlaskConical className="h-3.5 w-3.5" />} tone="fact"
          >
            <div className="mt-2 flex flex-wrap gap-1">
              {(arch.tech_stack ?? []).slice(0, 8).map((t: unknown, i: number) => (
                <Chip key={i} cls="border-success/40 text-success">{text(t)}</Chip>
              ))}
            </div>
            <div className="mt-1.5 flex flex-wrap gap-1">
              {metrics.map((m) => (
                <Chip key={m.id} cls={m.value === null || m.value === undefined ? "border-warning/50 text-warning" : "border-success/50 text-success"}>
                  {text(m.name)} = {m.value === null || m.value === undefined ? "待填" : text(m.value)}
                </Chip>
              ))}
            </div>
          </NodeCard>

          <Connector label="产出" />

          {/* 产物 */}
          <NodeCard
            kind="事实" title={`${artifacts.length} 个产物文件`}
            sub={artifacts.length ? "点击文件名可直接预览 / 下载" : "本次运行还没落盘产物"}
            icon={<FolderTree className="h-3.5 w-3.5" />} tone="fact"
          >
            <div className="mt-2 space-y-0.5">
              {artifacts.slice(0, 8).map((a) => (
                <a key={a.id} href={fileUrl(runId, String(a.path))} target="_blank" rel="noreferrer"
                  className="block truncate font-mono text-[0.65rem] text-track-thesis hover:underline">
                  · {a.path} · {Math.round(Number(a.bytes ?? 0) / 1024)}KB · {a.produced_by ?? "?"}
                </a>
              ))}
              {artifacts.length === 0 && <p className="font-mono text-[0.65rem] text-muted-foreground">暂无产物</p>}
            </div>
          </NodeCard>

          <Connector label="验证" />

          {/* 证据 */}
          <NodeCard
            kind="证据" title={`${experiments.length} 个实验 · ${runs.length} 次真实运行`}
            sub={runs.length ? "指标来自真实 stdout，不是手填" : "这次运行没有记录实验"}
            icon={<PlayCircle className="h-3.5 w-3.5" />} tone="evidence"
          >
            <div className="mt-2 space-y-0.5">
              {experiments.slice(0, 3).map((e) => (
                <p key={e.id} className="truncate font-mono text-[0.65rem] text-muted-foreground">
                  · {e.id} {text(e.name)} · {text(e.status) || "?"} · {(e.metrics ?? []).length} 指标
                </p>
              ))}
              {runs.slice(-2).map((r) => (
                <p key={r.id} className="truncate font-mono text-[0.65rem] text-muted-foreground">
                  · {r.id} · exit {r.exit_code ?? "?"} · {text(r.cmd).slice(0, 40)}
                </p>
              ))}
              {runs.length > 0 && (
                <a href={fileUrl(runId, String(runs[runs.length - 1].log_path ?? ""))} target="_blank" rel="noreferrer"
                  className="block font-mono text-[0.65rem] text-track-thesis hover:underline">
                  查看运行日志 →
                </a>
              )}
            </div>
          </NodeCard>

          <Connector label="写论文" />

          {/* 论文 */}
          <NodeCard
            kind="事实" title={`${(thesis.outline ?? []).length} 节 · ${(thesis.claims ?? []).length} 条论断 · ${(thesis.citations ?? []).length} 篇引用`}
            sub={String(thesis.abstract ?? "尚未产出摘要").slice(0, 160)}
            icon={<FileText className="h-3.5 w-3.5" />} tone="thesis"
          >
            <div className="mt-2 flex flex-wrap gap-1">
              {(thesis.claims ?? []).slice(0, 4).map((c: AnyRec) => (
                <Chip key={c.id} cls={c.evidence ? "border-success/50 text-success" : "border-warning/50 text-warning"}>
                  {c.id} {c.evidence ? "有证据" : "待证据"}
                </Chip>
              ))}
            </div>
          </NodeCard>

          <Connector label="过闸门" />

          {/* 审查 */}
          <NodeCard
            kind="证据" title={`闸门 ${gatePass}/${gateCount || 8} 通过`}
            sub={`当前阶段：${project.meta?.stage ?? "—"} · 已完成 ${(project.meta?.stages_done ?? []).join(" / ") || "无"}`}
            icon={<ShieldCheck className="h-3.5 w-3.5" />} tone="evidence"
          >
            <div className="mt-2 flex flex-wrap gap-1">
              {Object.entries(gates).map(([k, v]: [string, AnyRec]) => (
                <Chip key={k} cls={v?.status === "pass" ? "border-success/60 text-success" : "border-destructive/60 text-destructive"}>
                  <Circle className={cn("h-1.5 w-1.5", v?.status === "pass" ? "fill-success text-success" : "fill-destructive text-destructive")} />
                  {k}
                </Chip>
              ))}
            </div>
          </NodeCard>
        </div>
      </div>

      <p className="font-mono text-[0.65rem] text-muted-foreground">
        数据直接读 <span className="text-foreground">runs/{runId}/project.json</span>，图上的数字与产物都是这一次运行的真实结果；缺项显示「待填」而不是补零。
      </p>
    </div>
  );
}
