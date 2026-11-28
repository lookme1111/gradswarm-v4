import { useEffect, useRef, useState } from "react";
import { Play, RotateCcw, Square, SlidersHorizontal, Sparkles } from "lucide-react";
import { Link } from "@tanstack/react-router";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { PRESETS, SCHOOLS, TIERS, useRun } from "@/lib/store";
import type { TopicConfig } from "@/types";

const splitList = (raw: string, sep: string) =>
  raw.split(sep).map((s) => s.trim()).filter(Boolean);

type GroupKey = "topic" | "tpl" | "run";
const DEFAULT_OPEN: Record<GroupKey, boolean> = { topic: true, tpl: false, run: false };

export function ConfigPanel() {
  const { config, setConfig, setTopic, startRun, stopRun, resetRun, phase, project } = useRun();
  const running = phase === "running";
  const t = config.topic;
  const tier = TIERS.find((x) => x.id === config.tier) ?? TIERS[0];
  const schoolName = SCHOOLS.find((s) => s.id === config.school)?.name ?? config.school;
  const [open, setOpen] = useState<Record<GroupKey, boolean>>(DEFAULT_OPEN);
  const toggle = (k: GroupKey) => setOpen((o) => ({ ...o, [k]: !o[k] }));
  const allOpen = open.topic && open.tpl && open.run;

  const [kwRaw, setKwRaw] = useState(t.keywords.join(", "));
  const [goalsRaw, setGoalsRaw] = useState(t.goals.join("\n"));
  const [consRaw, setConsRaw] = useState(t.constraints.join("\n"));
  const lastPush = useRef({ kw: t.keywords, goals: t.goals, cons: t.constraints });

  useEffect(() => {
    if (t.keywords !== lastPush.current.kw) { setKwRaw(t.keywords.join(", ")); lastPush.current.kw = t.keywords; }
    if (t.goals !== lastPush.current.goals) { setGoalsRaw(t.goals.join("\n")); lastPush.current.goals = t.goals; }
    if (t.constraints !== lastPush.current.cons) { setConsRaw(t.constraints.join("\n")); lastPush.current.cons = t.constraints; }
  }, [t]);

  // 面板必须跟随“当前这条运行”的题录，而不是永远挂着写死的 PRESET：
  // 跑完 live 后如果还显示示例题目，用户会误以为产物对应那个题。
  const runKey = project?.meta?.run_id ?? "";
  useEffect(() => {
    if (!project) return;
    const tp = (project.raw?.topic ?? {}) as Record<string, any>;
    const cons = [
      ...(Array.isArray(tp.constraints?.software) ? tp.constraints.software : []),
      ...(Array.isArray(tp.constraints?.hardware) ? tp.constraints.hardware : []),
    ].filter(Boolean) as string[];
    setTopic({
      title: String(tp.title ?? ""),
      major: String(tp.major ?? ""),
      keywords: Array.isArray(tp.keywords) ? tp.keywords.map(String) : [],
      background: String(tp.background ?? ""),
      problem: String(tp.problem ?? ""),
      goals: Array.isArray(tp.objectives) ? tp.objectives.map(String) : [],
      constraints: cons,
    });
  }, [runKey, project, setTopic]);

  const pushKeywords = (raw: string) => { setKwRaw(raw); const p = splitList(raw, ","); lastPush.current.kw = p; setTopic({ keywords: p }); };
  const pushGoals = (raw: string) => { setGoalsRaw(raw); const p = splitList(raw, "\n"); lastPush.current.goals = p; setTopic({ goals: p }); };
  const pushConstraints = (raw: string) => { setConsRaw(raw); const p = splitList(raw, "\n"); lastPush.current.cons = p; setTopic({ constraints: p }); };
  const loadPreset = (preset: TopicConfig) => { setTopic(preset); toast.success("已载入题目配置"); };

  const runBtn = running ? (
    <Button type="button" variant="destructive" onClick={stopRun} className="h-9 gap-1.5">
      <Square className="h-3.5 w-3.5" aria-hidden /> 中止
    </Button>
  ) : (
    <Button type="button" onClick={startRun} className="h-9 gap-1.5">
      <Play className="h-3.5 w-3.5" aria-hidden /> {config.tier === "mock" ? "运行全流程 (mock)" : "运行全流程 (live)"}
    </Button>
  );
  const wizardBtn = (
    <Link to="/wizard" className="inline-flex h-9 items-center gap-1.5 border border-track-design px-3 font-mono text-xs text-track-design transition-colors hover:bg-track-design/10">
      <Sparkles className="h-3.5 w-3.5" aria-hidden /> 选题向导
    </Link>
  );
  const resetBtn = (
    <Button type="button" variant="outline" onClick={resetRun} className="h-9 gap-1.5">
      <RotateCcw className="h-3.5 w-3.5" aria-hidden /> 重置
    </Button>
  );

  const Group = ({ k, title, summary, children }: { k: GroupKey; title: string; summary: string; children: React.ReactNode }) => (
    <details open={open[k]} className="hairline group bg-background">
      <summary
        onClick={(e) => { e.preventDefault(); toggle(k); }}
        className="flex cursor-pointer list-none items-center justify-between gap-2 px-3 py-2.5"
      >
        <span className="label-tag flex shrink-0 items-center gap-1.5">
          <span className="inline-block transition-transform group-open:rotate-90">▸</span>{title}
        </span>
        <span className="min-w-0 flex-1 truncate text-right text-xs text-muted-foreground">{summary}</span>
      </summary>
      <div className="space-y-3 border-t border-border p-3">{children}</div>
    </details>
  );

  return (
    <section className="hairline bg-card flex flex-col lg:h-full lg:min-h-0">
      <div className="sticky-bar flex flex-wrap items-center gap-2 border-b border-border px-4 py-2.5">
        <SlidersHorizontal className="h-4 w-4 shrink-0 text-track-design" aria-hidden />
        {wizardBtn}{runBtn}{resetBtn}
        <span className="ml-auto font-mono text-xs text-muted-foreground">
          {running ? "running…" : `seed=${config.seed}`}
        </span>
      </div>

      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4 pb-24 lg:pb-4">
        <button
          type="button"
          onClick={() => setOpen(allOpen ? DEFAULT_OPEN : { topic: true, tpl: true, run: true })}
          className="font-mono text-xs text-track-design hover:underline"
        >
          {allOpen ? "收起全部" : "展开全部"}
        </button>
        <fieldset disabled={running} className="min-w-0 space-y-3 disabled:opacity-60">
          <Group k="topic" title="题目 · topics/*.yaml" summary={t.title}>
            <div className="grid gap-2">
              {PRESETS.map((p, i) => (
                <button key={p.title} type="button" onClick={() => loadPreset(p)}
                  className="hairline group bg-background px-3 py-2 text-left transition-colors hover:border-track-design">
                  <span className="label-tag text-track-design">preset {i + 1} · {p.major}</span>
                  <span className="mt-0.5 block text-sm text-foreground group-hover:text-track-design">{p.title}</span>
                </button>
              ))}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="cfg-title" className="text-xs text-muted-foreground">题目 title</Label>
              <Input id="cfg-title" value={t.title} onChange={(e) => setTopic({ title: e.target.value })} />
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="cfg-major" className="text-xs text-muted-foreground">专业 major</Label>
                <Input id="cfg-major" value={t.major} onChange={(e) => setTopic({ major: e.target.value })} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="cfg-source" className="text-xs text-muted-foreground">数据来源 data_source</Label>
                <Input id="cfg-source" value={t.data_source} onChange={(e) => setTopic({ data_source: e.target.value })} />
              </div>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="cfg-kw" className="text-xs text-muted-foreground">关键词 keywords（逗号分隔）</Label>
              <Input id="cfg-kw" value={kwRaw} onChange={(e) => pushKeywords(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="cfg-bg" className="text-xs text-muted-foreground">背景 background</Label>
              <Textarea id="cfg-bg" rows={2} value={t.background} onChange={(e) => setTopic({ background: e.target.value })} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="cfg-problem" className="text-xs text-muted-foreground">问题 problem</Label>
              <Textarea id="cfg-problem" rows={2} value={t.problem} onChange={(e) => setTopic({ problem: e.target.value })} />
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="cfg-goals" className="text-xs text-muted-foreground">目标 goals（换行分隔）</Label>
                <Textarea id="cfg-goals" rows={3} value={goalsRaw} onChange={(e) => pushGoals(e.target.value)} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="cfg-cons" className="text-xs text-muted-foreground">约束 constraints（换行分隔）</Label>
                <Textarea id="cfg-cons" rows={3} value={consRaw} onChange={(e) => pushConstraints(e.target.value)} />
              </div>
            </div>
          </Group>

          <Group k="tpl" title="模板与模型" summary={`${schoolName} · ${config.citation === "gbt7714" ? "GB/T" : "APA"} · ${tier.label}`}>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">学校模板</Label>
                <Select value={config.school} onValueChange={(v) => setConfig({ school: v })}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>{SCHOOLS.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">引用格式</Label>
                <Select value={config.citation} onValueChange={(v) => setConfig({ citation: v as "gbt7714" | "apa" })}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="gbt7714">GB/T 7714</SelectItem>
                    <SelectItem value="apa">APA</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs text-muted-foreground">模型分档 · models.yaml</Label>
              <Select value={config.tier} onValueChange={(v) => setConfig({ tier: v as typeof config.tier })}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  {TIERS.map((x) => (
                    <SelectItem key={x.id} value={x.id} disabled={!x.available}>
                      {x.label}{x.available ? "" : "（Web端未接入）"}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <p className="font-mono text-xs text-muted-foreground">
                <span className="text-track-design">{tier.cost}</span> · {tier.note}
              </p>
            </div>
          </Group>

          <Group k="run" title="运行参数" summary={`seed=${config.seed}${config.injectFailure ? " · fail" : ""}`}>
            <div className="space-y-1.5">
              <Label htmlFor="cfg-seed" className="text-xs text-muted-foreground">随机种子 seed（同 seed 字节级可复现）</Label>
              <Input id="cfg-seed" type="number" value={config.seed}
                onChange={(e) => setConfig({ seed: Number(e.target.value) || 0 })} className="font-mono" />
            </div>
            <div className="hairline flex items-start justify-between gap-3 bg-background px-3 py-2.5">
              <div className="space-y-0.5">
                <Label htmlFor="cfg-fail" className="text-sm text-foreground">注入执行失败</Label>
                <p className="text-xs text-warning">演示 g5 拦截：RUN2 失败→指标 TODO-待填→论文轨不放行</p>
              </div>
              <Switch id="cfg-fail" checked={config.injectFailure}
                onCheckedChange={(v) => setConfig({ injectFailure: v === true })} />
            </div>
          </Group>
        </fieldset>
      </div>

      <div className="fixed inset-x-0 bottom-0 z-40 flex gap-2 border-t border-border bg-card/95 p-3 backdrop-blur lg:hidden">
        {runBtn}{resetBtn}
      </div>
    </section>
  );
}
