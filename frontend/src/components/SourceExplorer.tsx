import { Link } from "@tanstack/react-router";
import { toast } from "sonner";
import { Copy, Download, FileJson, FlaskConical, Play } from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { useRun } from "@/lib/store";
import { download } from "@/lib/verify";
import { EmptyState } from "@/components/EmptyState";
import type { Metric, ProjectJson } from "@/types";

export function SourceExplorer() {
  const { project } = useRun();
  if (!project) {
    return (
      <EmptyState
        icon={<FileJson className="h-10 w-10" aria-hidden />}
        title="尚未生成事实源"
        description="project.json 是唯一数据真源。先到工作台配置题目并运行流水线，runner 真跑回填指标后即可在此浏览。"
        action={
          <Button asChild>
            <Link to="/"><Play className="size-4" /> 去工作台运行</Link>
          </Button>
        }
      />
    );
  }
  const p = project;
  const gatesPassed = p.meta.gates.filter((g) => g.status === "passed").length;

  const copyJson = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(p, null, 2));
      toast.success("project.json 已复制到剪贴板");
    } catch {
      toast.error("复制失败，请改用下载");
    }
  };

  return (
    <div className="space-y-5">
      <header className="reveal hairline bg-card p-4 sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="label-tag mb-1">single source of truth</p>
            <h1 className="font-display text-xl font-bold tracking-tight text-foreground sm:text-2xl break-all">
              runs/{p.meta.run_id}/project.json
            </h1>
            <div className="mt-2 flex flex-wrap gap-2 font-mono text-xs">
              <span className="hairline bg-secondary px-2 py-0.5 text-track-design">mode: {p.meta.mode}</span>
              <span className="hairline bg-secondary px-2 py-0.5 text-foreground">seed: {p.meta.seed}</span>
              <span className="hairline bg-secondary px-2 py-0.5 text-muted-foreground">profile: {p.meta.profile}</span>
            </div>
          </div>
          <div className="flex shrink-0 gap-2">
            <Button type="button" variant="outline" size="sm" onClick={copyJson} className="font-mono">
              <Copy className="size-3.5" /> 复制
            </Button>
            <Button type="button" size="sm" onClick={() => download("project.json", JSON.stringify(p, null, 2), "application/json")} className="font-mono">
              <Download className="size-3.5" /> 下载
            </Button>
          </div>
        </div>
      </header>

      <Tabs defaultValue="overview" className="reveal w-full" data-reveal-delay="120">
        <TabsList className="page-sticky flex h-auto w-full justify-start gap-1 overflow-x-auto bg-secondary p-1 [&>*]:shrink-0">
          <TabsTrigger value="overview" className="font-mono text-xs">概览</TabsTrigger>
          <TabsTrigger value="design" className="font-mono text-xs">design.*</TabsTrigger>
          <TabsTrigger value="thesis" className="font-mono text-xs">thesis.*</TabsTrigger>
          <TabsTrigger value="meta" className="font-mono text-xs">meta·repro</TabsTrigger>
          <TabsTrigger value="artifacts" className="font-mono text-xs">产物</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="mt-4">
          <Overview p={p} gatesPassed={gatesPassed} />
        </TabsContent>
        <TabsContent value="design" className="mt-4">
          <DesignTab p={p} />
        </TabsContent>
        <TabsContent value="thesis" className="mt-4">
          <ThesisTab p={p} />
        </TabsContent>
        <TabsContent value="meta" className="mt-4">
          <MetaTab p={p} />
        </TabsContent>
        <TabsContent value="artifacts" className="mt-4">
          <ArtifactsTab p={p} />
        </TabsContent>
      </Tabs>
    </div>
  );
}

function Stat({ label, value, tone }: { label: string; value: string | number; tone?: string }) {
  return (
    <div className="hairline bg-card p-4">
      <p className="label-tag">{label}</p>
      <p className={`mt-1 font-mono text-2xl font-semibold ${tone ?? "text-foreground"}`}>{value}</p>
    </div>
  );
}

function Overview({ p, gatesPassed }: { p: ProjectJson; gatesPassed: number }) {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <Stat label="metrics" value={p.design.metrics.length} tone="text-track-design" />
        <Stat label="runs" value={p.design.runs.length} />
        <Stat label="claims" value={p.thesis.claims.length} tone="text-track-thesis" />
        <Stat label="gates 通过" value={`${gatesPassed}/${p.meta.gates.length}`} tone={gatesPassed === p.meta.gates.length ? "text-success" : "text-warning"} />
        <Stat label="artifacts" value={p.design.artifacts.length} />
      </div>
      <section className="hairline bg-card p-4">
        <p className="label-tag mb-2">data_sources</p>
        {p.data_sources.length ? p.data_sources.map((d) => (
          <div key={d.name} className="flex flex-wrap items-center gap-2 py-1 text-sm">
            <span className={`font-mono text-xs px-2 py-0.5 hairline ${d.kind === "synthetic" ? "text-warning bg-secondary" : "text-success bg-secondary"}`}>{d.kind}</span>
            <span className="text-foreground">{d.name}</span>
            <span className="text-muted-foreground text-xs">{d.description}</span>
          </div>
        )) : <p className="text-sm text-muted-foreground">无数据来源</p>}
      </section>
    </div>
  );
}

function StatusTag({ status }: { status: string }) {
  const map: Record<string, string> = {
    ok: "text-success", passed: "text-success", todo: "text-destructive",
    failed: "text-destructive", pending: "text-muted-foreground", skipped: "text-muted-foreground",
  };
  return <span className={`font-mono text-xs ${map[status] ?? "text-foreground"}`}>{status}</span>;
}

function MetricTable({ metrics }: { metrics: Metric[] }) {
  return (
    <div className="overflow-x-auto hairline bg-card">
      <table className="w-full min-w-[560px] text-left text-sm">
        <thead className="bg-secondary font-mono text-xs text-muted-foreground">
          <tr>
            <th className="px-3 py-2">name</th><th className="px-3 py-2">value</th>
            <th className="px-3 py-2">unit</th><th className="px-3 py-2">source_run</th><th className="px-3 py-2">status</th>
          </tr>
        </thead>
        <tbody className="font-mono text-xs">
          {metrics.map((m) => (
            <tr key={m.id} className="border-t border-border">
              <td className="px-3 py-2 text-foreground">{m.name}</td>
              <td className={`px-3 py-2 ${m.value === null ? "text-destructive" : "text-track-design"}`}>
                {m.value === null ? "TODO-待填" : m.value}
              </td>
              <td className="px-3 py-2 text-muted-foreground">{m.unit || "—"}</td>
              <td className="px-3 py-2 text-muted-foreground">{m.source_run}</td>
              <td className="px-3 py-2"><StatusTag status={m.status} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DesignTab({ p }: { p: ProjectJson }) {
  const d = p.design;
  return (
    <div className="space-y-5">
      <section>
        <p className="label-tag mb-2">design.metrics</p>
        <MetricTable metrics={d.metrics} />
      </section>
      <section>
        <p className="label-tag mb-2">design.runs</p>
        <div className="space-y-3">
          {d.runs.map((r) => (
            <div key={r.id} className="hairline bg-card p-3">
              <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
                <span className="text-track-design font-semibold">{r.id}</span>
                <StatusTag status={r.status} />
                <span className="text-muted-foreground">exit {r.exit_code}</span>
                <span className="text-muted-foreground">{r.duration_ms}ms</span>
              </div>
              <p className="mt-1 font-mono text-xs text-foreground break-all">$ {r.cmd}</p>
              <pre className="mt-2 overflow-auto bg-secondary p-2 font-mono text-xs text-muted-foreground">{r.stdout.join("\n")}</pre>
            </div>
          ))}
        </div>
      </section>
      <section>
        <p className="label-tag mb-2">design.experiments</p>
        <div className="space-y-2">
          {d.experiments.map((e) => (
            <div key={e.id} className="hairline bg-card p-3 text-sm">
              <div className="flex items-center gap-2"><span className="text-foreground">{e.name}</span><StatusTag status={e.status} /></div>
              <p className="mt-1 text-xs text-muted-foreground">{e.conclusion}</p>
            </div>
          ))}
        </div>
      </section>
      <section className="space-y-2">
        <p className="label-tag">scope / survey / architecture / interfaces</p>
        <Fold title="design.scope">{JSON.stringify(d.scope, null, 2)}</Fold>
        <Fold title="design.survey">{JSON.stringify(d.survey, null, 2)}</Fold>
        <Fold title="design.architecture">{JSON.stringify(d.architecture, null, 2)}</Fold>
        <Fold title={`design.interfaces (${d.interfaces.length})`}>{JSON.stringify(d.interfaces, null, 2)}</Fold>
      </section>
    </div>
  );
}

function Fold({ title, children }: { title: string; children: string }) {
  return (
    <details className="hairline bg-card group">
      <summary className="cursor-pointer list-none px-3 py-2 font-mono text-xs text-track-design hover:bg-secondary">
        <span className="mr-2 inline-block transition-transform group-open:rotate-90">▸</span>{title}
      </summary>
      <pre className="overflow-auto border-t border-border bg-secondary p-3 font-mono text-xs text-muted-foreground">{children}</pre>
    </details>
  );
}

function ThesisTab({ p }: { p: ProjectJson }) {
  const t = p.thesis;
  return (
    <div className="space-y-5">
      <section>
        <p className="label-tag mb-2">thesis.chapters</p>
        {t.chapters.length ? t.chapters.map((c) => (
          <div key={c.id} className="hairline bg-card mb-2 p-3">
            <p className="font-display text-sm font-semibold text-track-thesis">{c.title}</p>
            <ul className="mt-1 list-disc pl-5 text-xs text-muted-foreground">
              {c.key_points.map((k) => <li key={k}>{k}</li>)}
            </ul>
          </div>
        )) : <p className="text-sm text-destructive font-mono">论文轨未执行（上游闸门拦截）</p>}
      </section>
      <section>
        <p className="label-tag mb-2">thesis.claims ({t.claims.length})</p>
        <div className="overflow-x-auto hairline bg-card">
          <table className="w-full min-w-[520px] text-left font-mono text-xs">
            <thead className="bg-secondary text-muted-foreground"><tr><th className="px-3 py-2">id</th><th className="px-3 py-2">text</th><th className="px-3 py-2">source</th></tr></thead>
            <tbody>
              {t.claims.map((c) => (
                <tr key={c.id} className="border-t border-border">
                  <td className="px-3 py-2 text-track-design">{c.id}</td>
                  <td className="px-3 py-2 text-foreground">{c.text}</td>
                  <td className="px-3 py-2 text-muted-foreground">{c.source.type}:{c.source.ref}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className="hairline bg-card p-3">
        <p className="label-tag mb-1">thesis.review</p>
        <p className="text-sm text-foreground">{t.review.summary}</p>
        <div className="mt-2 space-y-1">
          {t.review.issues.map((i, idx) => (
            <p key={idx} className="font-mono text-xs">
              <span className={i.severity === "blocker" ? "text-destructive" : i.severity === "major" ? "text-warning" : "text-muted-foreground"}>[{i.severity}]</span>
              <span className="text-muted-foreground"> {i.location} · {i.message}</span>
            </p>
          ))}
        </div>
      </section>
      <div className="grid grid-cols-2 gap-3">
        <Stat label="defense 问题" value={t.defense.length} tone="text-track-thesis" />
        <Stat label="citations" value={t.citations.length} />
      </div>
    </div>
  );
}

function MetaTab({ p }: { p: ProjectJson }) {
  return (
    <div className="space-y-5">
      <section>
        <p className="label-tag mb-2">meta.steps</p>
        <div className="overflow-x-auto hairline bg-card">
          <table className="w-full min-w-[420px] text-left font-mono text-xs">
            <thead className="bg-secondary text-muted-foreground"><tr><th className="px-3 py-2">name</th><th className="px-3 py-2">status</th><th className="px-3 py-2">rework</th></tr></thead>
            <tbody>
              {p.meta.steps.map((s) => (
                <tr key={s.name} className="border-t border-border">
                  <td className="px-3 py-2 text-foreground">{s.name}</td>
                  <td className="px-3 py-2"><StatusTag status={s.status} /></td>
                  <td className="px-3 py-2 text-muted-foreground">{s.rework_rounds}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section>
        <p className="label-tag mb-2">meta.gates</p>
        <div className="grid gap-2 sm:grid-cols-2">
          {p.meta.gates.map((g) => (
            <div key={g.id} className="hairline bg-card flex items-center justify-between px-3 py-2 font-mono text-xs">
              <span className="text-foreground">{g.id} · {g.label}</span><StatusTag status={g.status} />
            </div>
          ))}
        </div>
      </section>
      <section>
        <p className="label-tag mb-2">repro.runs</p>
        <div className="space-y-2">
          {p.repro.runs.map((r) => (
            <div key={r.id} className="hairline bg-card p-3 font-mono text-xs">
              <span className="text-track-design">{r.id}</span> <span className="text-muted-foreground">exit {r.exit_code}</span>
              <p className="mt-1 text-foreground break-all">$ {r.cmd}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

function MetricChart({ p }: { p: ProjectJson }) {
  const get = (id: string) => p.design.metrics.find((m) => m.id === id)?.value ?? null;
  const base = get("m_baseline_rmse");
  const model = get("m_rmse");
  if (base === null || model === null) {
    return <p className="font-mono text-xs text-destructive">指标为 TODO-待填，无法绘图（执行失败不编数）。</p>;
  }
  const max = Math.max(base, model) * 1.2 || 1;
  const h = (v: number) => Math.max(4, Math.round((v / max) * 120));
  const bars = [
    { x: 60, v: base, label: "基线 RMSE", fill: "var(--muted-foreground)" },
    { x: 190, v: model, label: "模型 RMSE", fill: "var(--track-design)" },
  ];
  return (
    <svg viewBox="0 0 320 190" className="w-full max-w-md" role="img" aria-label="基线与模型 RMSE 对比柱状图">
      <line x1="30" y1="150" x2="300" y2="150" stroke="var(--border)" strokeWidth="1" />
      {bars.map((b) => (
        <g key={b.label}>
          <rect x={b.x} y={150 - h(b.v)} width="60" height={h(b.v)} fill={b.fill} />
          <text x={b.x + 30} y={142 - h(b.v)} textAnchor="middle" fontSize="12" fill="var(--foreground)" fontFamily="var(--font-mono)">{b.v}</text>
          <text x={b.x + 30} y="168" textAnchor="middle" fontSize="11" fill="var(--muted-foreground)" fontFamily="var(--font-mono)">{b.label}</text>
        </g>
      ))}
      <text x="30" y="184" fontSize="10" fill="var(--muted-foreground)" fontFamily="var(--font-mono)">单位 kWh · 数据来自 RUN2 真跑回填</text>
    </svg>
  );
}

function ArtifactsTab({ p }: { p: ProjectJson }) {
  return (
    <div className="space-y-3">
      {p.design.artifacts.map((a) => (
        <div key={a.path} className="hairline bg-card p-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs text-foreground break-all">{a.path}</span>
            <span className="hairline bg-secondary px-2 py-0.5 font-mono text-xs text-track-thesis">{a.kind}</span>
          </div>
          {a.kind === "figure" ? (
            <div className="mt-3"><MetricChart p={p} /></div>
          ) : a.content ? (
            <pre className="mt-2 overflow-auto bg-secondary p-3 font-mono text-xs text-muted-foreground">{a.content}</pre>
          ) : (
            <p className="mt-2 flex items-center gap-1 text-xs text-muted-foreground"><FlaskConical className="size-3.5" /> 无内联内容</p>
          )}
        </div>
      ))}
    </div>
  );
}
