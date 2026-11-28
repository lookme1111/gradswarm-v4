import { Check, CheckCircle2, Circle, Loader2, Lock, RotateCcw, Workflow, X, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";
import { useRun } from "@/lib/store";
import { AGENT_META, GATE_META } from "@/lib/engine";
import type { AgentId, AgentRunState, AgentStatus, GateRunState } from "@/types";

type Accent = "design" | "thesis" | "core";

const DESIGN_IDS: AgentId[] = ["scope", "survey", "architect", "builder", "runner"];
const THESIS_IDS: AgentId[] = ["writer", "reviewer", "defender"];

const ACCENT_TEXT: Record<Accent, string> = {
  design: "text-track-design",
  thesis: "text-track-thesis",
  core: "text-primary",
};

const STATUS_META: Record<AgentStatus, { label: string; cls: string; Icon: typeof Circle }> = {
  pending: { label: "待命", cls: "text-muted-foreground", Icon: Circle },
  running: { label: "运行中", cls: "text-track-design", Icon: Loader2 },
  passed: { label: "通过", cls: "text-success", Icon: CheckCircle2 },
  failed: { label: "失败", cls: "text-destructive", Icon: XCircle },
  rework: { label: "返工", cls: "text-warning", Icon: RotateCcw },
};

const PHASE_LABEL: Record<string, { text: string; cls: string }> = {
  idle: { text: "待命", cls: "text-muted-foreground border-border" },
  running: { text: "运行中", cls: "text-track-design border-track-design/40" },
  done: { text: "exit 0", cls: "text-success border-success/40" },
  blocked: { text: "exit 1", cls: "text-destructive border-destructive/40" },
};

function GateChip({ gate }: { gate?: GateRunState }) {
  if (!gate) return null;
  const style =
    gate.status === "passed"
      ? { Icon: Check, cls: "text-success border-success/40 bg-success/10" }
      : gate.status === "failed"
        ? { Icon: X, cls: "text-destructive border-destructive/40 bg-destructive/10" }
        : { Icon: Circle, cls: "text-muted-foreground border-border bg-secondary" };
  const { Icon } = style;
  return (
    <span className={cn("inline-flex shrink-0 items-center gap-1 border px-1.5 py-0.5 font-mono text-[0.6rem]", style.cls)}>
      <Icon className="h-3 w-3" aria-hidden />
      <span className="font-semibold">{gate.id}</span>
      <span className="hidden opacity-80 sm:inline">{gate.label}</span>
    </span>
  );
}

function AgentCard({ id, accent, state, gate }: { id: AgentId; accent: Accent; state?: AgentRunState; gate?: GateRunState }) {
  const meta = AGENT_META[id];
  const status: AgentStatus = state?.status ?? "pending";
  const rounds = state?.rounds ?? 0;
  const sm = STATUS_META[status];
  const { Icon } = sm;
  const running = status === "running";
  return (
    <div
      className={cn(
        "hairline bg-card px-3 py-2 transition-colors",
        running && "border-track-design/50",
        status === "failed" && "border-destructive/50",
        status === "passed" && "border-success/30",
      )}
    >
      <div className="flex items-center gap-2">
        <span className={cn("font-mono text-sm font-bold", ACCENT_TEXT[accent])}>{meta.name}</span>
        <span className="border border-border bg-secondary px-1.5 py-0.5 font-mono text-[0.6rem] text-muted-foreground">
          {meta.cmd}
        </span>
        <span className={cn("ml-auto flex shrink-0 items-center gap-1.5 font-mono text-[0.65rem]", sm.cls)}>
          <span className={cn("inline-flex h-5 w-5 items-center justify-center", running && "animate-pulse-node")}>
            <Icon className={cn("h-4 w-4", running && "animate-spin")} aria-hidden />
          </span>
          {status === "rework" ? `返工 ${rounds}/2` : sm.label}
        </span>
      </div>
      <div className="mt-0.5 flex items-center justify-between gap-2">
        <p className="min-w-0 truncate text-xs text-muted-foreground">{meta.desc}</p>
        <GateChip gate={gate} />
      </div>
    </div>
  );
}

function TrackColumn({ title, note, accent, ids, agents, gates, locked }: {
  title: string; note: string; accent: Accent; ids: AgentId[];
  agents: AgentRunState[]; gates: GateRunState[]; locked?: boolean;
}) {
  const lineFor = (status: AgentStatus) =>
    status === "passed" ? "bg-success/50"
      : status === "failed" ? "bg-destructive/50"
        : status === "rework" ? "bg-warning/50"
          : status === "running" ? (accent === "design" ? "bg-track-design/70" : "bg-track-thesis/70")
            : "bg-border";
  const dotFor = (status: AgentStatus) =>
    status === "passed" ? "border-success bg-success"
      : status === "failed" ? "border-destructive bg-destructive"
        : status === "rework" ? "border-warning bg-warning"
          : status === "running" ? (accent === "design" ? "border-track-design bg-track-design" : "border-track-thesis bg-track-thesis")
            : "border-border bg-muted-foreground/40";
  return (
    <div className={cn("space-y-1.5", locked && "lg:border-l lg:border-border lg:pl-4")}>
      <div className="mb-1 flex items-center justify-between gap-2">
        <h3 className={cn("flex items-center gap-1.5 font-mono text-xs font-bold uppercase tracking-wider", ACCENT_TEXT[accent])}>
          {locked && <Lock className="h-3.5 w-3.5" aria-hidden />}
          {title}
        </h3>
        <span className="label-tag">{note}</span>
      </div>
      {ids.map((id) => {
        const status: AgentStatus = agents.find((a) => a.id === id)?.status ?? "pending";
        const running = status === "running";
        return (
          <div key={id} className="flex items-stretch gap-2">
            <div className="flex w-3.5 shrink-0 flex-col items-center" aria-hidden>
              <span className={cn("w-px flex-1", lineFor(status))} />
              <span className={cn("h-1.5 w-1.5 shrink-0 rounded-full border", dotFor(status), running && "animate-pulse")} />
              <span className={cn("w-px flex-1", lineFor(status))} />
            </div>
            <div className="min-w-0 flex-1">
              <AgentCard
                id={id}
                accent={accent}
                state={agents.find((a) => a.id === id)}
                gate={gates.find((g) => g.id === GATE_META.find((x) => x.after === id)?.id)}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function PipelineBoard() {
  const { agents, gates, phase } = useRun();
  const orch = agents.find((a) => a.id === "orchestrator");
  const ph = PHASE_LABEL[phase] ?? PHASE_LABEL.idle;

  return (
    <section className="hairline bg-card">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-2">
        <h2 className="flex items-center gap-2 font-display text-sm font-bold">
          <Workflow className="h-4 w-4 text-primary" aria-hidden />
          流水线 · 9 agent / 8 闸门
        </h2>
        <span className={cn("border px-2 py-0.5 font-mono text-[0.65rem]", ph.cls)}>{ph.text}</span>
      </div>

      {phase === "idle" && (
        <p className="border-b border-border bg-secondary/50 px-3 py-1.5 text-xs text-muted-foreground">
          配置题目后点击运行，观察闸门放行与自动返工。
        </p>
      )}

      <div className="space-y-3 p-3">
        <AgentCard id="orchestrator" accent="core" state={orch} />
        <div className="flex justify-center" aria-hidden>
          <span className="h-3 w-px bg-primary/40" />
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <TrackColumn title="设计轨" note="写 design.*" accent="design" ids={DESIGN_IDS} agents={agents} gates={gates} />
          <TrackColumn title="论文轨" note="只读事实源" accent="thesis" ids={THESIS_IDS} agents={agents} gates={gates} locked />
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-border pt-2">
          <span className="label-tag">图例</span>
          {(Object.keys(STATUS_META) as AgentStatus[]).map((s) => {
            const { Icon, cls, label } = STATUS_META[s];
            return (
              <span key={s} className={cn("inline-flex items-center gap-1 font-mono text-[0.6rem]", cls)}>
                <Icon className="h-3 w-3" aria-hidden />
                {label}
              </span>
            );
          })}
        </div>
      </div>
    </section>
  );
}
