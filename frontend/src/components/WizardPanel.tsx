import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "@tanstack/react-router";
import { toast } from "sonner";
import {
  ArrowLeft, ArrowRight, Check, Loader2, Sparkles, Globe, Cpu, Box,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useRun } from "@/lib/store";
import { getDomain, listDomains, type DomainDetail, type DomainInfo, type WizardStepSpec } from "@/lib/api";

const DOMAIN_ICON: Record<string, typeof Globe> = { web: Globe, ic: Cpu, other: Box };

const WIZARD_DRAFT_KEY = "gradswarm.wizard.draft.v1";

type WizardDraft = {
  domainId: string | null;
  stepIdx: number;
  answers: Record<string, string | string[]>;
  comps: string[];
};

function loadDraft(): WizardDraft | null {
  try {
    const raw = localStorage.getItem(WIZARD_DRAFT_KEY);
    if (!raw) return null;
    const d = JSON.parse(raw) as WizardDraft;
    if (!d || typeof d.stepIdx !== "number" || !d.answers) return null;
    return d;
  } catch {
    return null;
  }
}

export function WizardPanel() {
  const { wizardRun, phase, config } = useRun();
  const [initial] = useState(loadDraft);
  const [domains, setDomains] = useState<DomainInfo[]>([]);
  const [domainId, setDomainId] = useState<string | null>(initial?.domainId ?? null);
  const [domain, setDomain] = useState<DomainDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  // 向导进度：steps 索引；-1 表示还在选方向
  const [stepIdx, setStepIdx] = useState(initial?.stepIdx ?? -1);
  const [answers, setAnswers] = useState<Record<string, string | string[]>>(initial?.answers ?? {});
  const [comps, setComps] = useState<string[]>(initial?.comps ?? []);
  const [generating, setGenerating] = useState(false);
  const running = phase === "running";

  const loadDomains = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const r = await listDomains();
      setDomains(r.domains ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadDomains(); }, [loadDomains]);

  // 刷新/重进后，按草稿里的 domainId 重新拉取方向详情，恢复中间态
  useEffect(() => {
    if (!initial?.domainId) return;
    let cancelled = false;
    setLoading(true);
    getDomain(initial.domainId)
      .then((d) => { if (!cancelled) setDomain(d); })
      .catch((e) => {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : String(e));
        setDomainId(null);
        setStepIdx(-1);
      })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 中间态持久化：回到方向选择时清除草稿
  useEffect(() => {
    try {
      if (domainId === null) {
        localStorage.removeItem(WIZARD_DRAFT_KEY);
        return;
      }
      const draft: WizardDraft = { domainId, stepIdx, answers, comps };
      localStorage.setItem(WIZARD_DRAFT_KEY, JSON.stringify(draft));
    } catch {
      /* 存储不可用时静默降级，不影响向导使用 */
    }
  }, [domainId, stepIdx, answers, comps]);

  const pickDomain = async (id: string) => {
    setDomainId(id);
    setLoading(true);
    setError("");
    try {
      const d = await getDomain(id);
      setDomain(d);
      setStepIdx(0);
      setAnswers({});
      setComps([]);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setDomainId(null);
    } finally {
      setLoading(false);
    }
  };

  const steps = useMemo<WizardStepSpec[]>(() => {
    const s = (domain?.wizard?.steps ?? []) as WizardStepSpec[];
    return s.filter((x) => x && x.type);
  }, [domain]);

  const hasComps = !!domain?.optimization_components?.length;
  // 总步数：steps + (ic 优化部件) + 确认
  const total = steps.length + (hasComps ? 1 : 0) + 1;

  const current = stepIdx < steps.length ? steps[stepIdx] : null;

  const setChoice = (field: string, id: string) => setAnswers((a) => ({ ...a, [field]: id }));
  const toggleMulti = (field: string, id: string) =>
    setAnswers((a) => {
      const cur = Array.isArray(a[field]) ? (a[field] as string[]) : [];
      return { ...a, [field]: cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id] };
    });
  const setText = (field: string, v: string) => setAnswers((a) => ({ ...a, [field]: v }));

  const canNext = () => {
    if (!current) return true;
    if (current.required) {
      const v = answers[current.field];
      return Array.isArray(v) ? v.length > 0 : !!v && String(v).trim() !== "";
    }
    return true;
  };

  const next = () => setStepIdx((i) => Math.min(i + 1, total - 1));
  const prev = () => {
    if (stepIdx <= 0) { setDomainId(null); setDomain(null); setStepIdx(-1); return; }
    setStepIdx((i) => i - 1);
  };

  const doGenerate = async () => {
    if (!domainId) return;
    setGenerating(true);
    try {
      const payload: Record<string, unknown> = { ...answers };
      if (hasComps) payload.optimization_components = comps;
      await wizardRun(domainId, payload);
      toast.success("题目已生成，开始运行全流程");
      // 已提交运行：清除向导草稿并回到初始，避免下次进入残留旧选题
      setDomain(null);
      setDomainId(null);
      setStepIdx(-1);
      setAnswers({});
      setComps([]);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
      setGenerating(false);
    }
  };

  // ---- 方向选择 ----
  if (domainId === null) {
    return (
      <div className="space-y-5">
        <header className="reveal hairline bg-card p-4 sm:p-5">
          <p className="label-tag mb-1.5">topic wizard · 选题向导</p>
          <h1 className="font-display text-xl font-bold tracking-tight text-foreground sm:text-2xl">确定毕业设计方向</h1>
          <p className="mt-2 text-sm text-muted-foreground">先选定方向，再逐步确认课题、类型、美观程度 / 协议架构等，平台据此生成题目并约束 AI。</p>
        </header>
        {error && <p className="hairline bg-card p-3 font-mono text-xs text-destructive">{error}</p>}
        {loading ? (
          <p className="hairline bg-card p-6 text-center font-mono text-xs text-muted-foreground">正在加载方向…</p>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            {domains.map((d) => {
              const Icon = DOMAIN_ICON[d.id] ?? Box;
              return (
                <button
                  key={d.id}
                  type="button"
                  onClick={() => pickDomain(d.id)}
                  className="hairline group bg-card p-5 text-left transition-colors hover:border-track-design"
                >
                  <span className="flex h-10 w-10 items-center justify-center border border-track-design text-track-design">
                    <Icon className="h-5 w-5" />
                  </span>
                  <p className="mt-3 font-display text-base font-bold text-foreground group-hover:text-track-design">{d.name}</p>
                  <p className="mt-1 text-sm text-muted-foreground">{d.description}</p>
                </button>
              );
            })}
          </div>
        )}
      </div>
    );
  }

  // ---- 确认页（最后一步） ----
  if (stepIdx >= total - 1) {
    const title = String(answers.title || "").trim();
    return (
      <div className="space-y-5">
        <header className="hairline bg-card p-4 sm:p-5">
          <p className="label-tag mb-1">确认生成</p>
          <h1 className="font-display text-xl font-bold tracking-tight text-foreground">确认你的选题</h1>
        </header>
        <div className="hairline bg-card p-5">
          <p className="label-tag mb-3">摘要</p>
          <dl className="space-y-2 font-mono text-sm">
            <div className="flex gap-3"><dt className="w-24 shrink-0 text-muted-foreground">方向</dt><dd className="text-foreground">{domain?.name}</dd></div>
            {steps.map((s) => {
              const v = answers[s.field];
              const label = s.type === "multi"
                ? (Array.isArray(v) ? v.map((id) => s.options?.find((o) => o.id === id)?.name ?? id).join("、") : "未选")
                : s.type === "choice"
                  ? (s.options?.find((o) => o.id === v)?.name ?? String(v ?? "未选"))
                  : String(v ?? "—");
              return (
                <div key={s.id} className="flex gap-3">
                  <dt className="w-24 shrink-0 text-muted-foreground">{s.title}</dt>
                  <dd className="break-all text-foreground">{label}</dd>
                </div>
              );
            })}
            {hasComps && (
              <div className="flex gap-3">
                <dt className="w-24 shrink-0 text-muted-foreground">优化部件</dt>
                <dd className="text-foreground">{comps.length ? comps.map((c) => domain?.optimization_components?.find((x) => x.id === c)?.name ?? c).join("、") : "（未选，按基础设计）"}</dd>
              </div>
            )}
            <div className="flex gap-3">
              <dt className="w-24 shrink-0 text-muted-foreground">运行模式</dt>
              <dd className={config.tier === "mock" ? "text-warning" : "text-track-design"}>{config.tier === "mock" ? "mock（离线演示）" : `live（${config.tier}）`}</dd>
            </div>
          </dl>
          {title && <p className="mt-3 font-mono text-xs text-muted-foreground">自定义标题：{title}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" onClick={prev}><ArrowLeft className="h-4 w-4" /> 上一步</Button>
          <Button onClick={doGenerate} disabled={generating || running}>
            {generating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            {generating ? "生成中…" : "生成题目并运行全流程"}
          </Button>
          {running && <span className="font-mono text-xs text-muted-foreground">正在运行…可稍后到工作台查看日志</span>}
        </div>
      </div>
    );
  }

  // ---- 优化部件页（ic 方向，steps 之后） ----
  if (stepIdx >= steps.length) {
    const compsList = domain?.optimization_components ?? [];
    return (
      <div className="space-y-5">
        <header className="hairline bg-card p-4 sm:p-5">
          <p className="label-tag mb-1">optimization components · 推荐优化部件</p>
          <h1 className="font-display text-xl font-bold tracking-tight text-foreground">选择优化方向（可选）</h1>
          <p className="mt-2 text-sm text-muted-foreground">勾选的部件会写入课题目标，引导后续设计；不选则按基础设计实现。</p>
        </header>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {compsList.map((c) => {
            const on = comps.includes(c.id);
            return (
              <button
                key={c.id}
                type="button"
                onClick={() => setComps((cur) => (on ? cur.filter((x) => x !== c.id) : [...cur, c.id]))}
                className={`hairline bg-card p-4 text-left transition-colors ${on ? "border-track-design" : "hover:border-track-design"}`}
              >
                <div className="flex items-center gap-2">
                  <span className={`flex h-4 w-4 items-center justify-center border ${on ? "border-track-design bg-track-design/20 text-track-design" : "border-border"}`}>
                    {on && <Check className="h-3 w-3" />}
                  </span>
                  <span className="font-mono text-sm font-semibold text-foreground">{c.name}</span>
                  {c.category && <span className="label-tag">{c.category}</span>}
                </div>
                <p className="mt-1.5 pl-6 text-xs text-muted-foreground">{c.description}</p>
              </button>
            );
          })}
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" onClick={prev}><ArrowLeft className="h-4 w-4" /> 上一步</Button>
          <Button onClick={next}>下一步 <ArrowRight className="h-4 w-4" /></Button>
        </div>
      </div>
    );
  }

  // ---- 分步表单 ----
  if (!current) return null;
  return (
    <div className="space-y-5">
      <header className="hairline bg-card p-4 sm:p-5">
        <p className="label-tag mb-1">{domain?.name} · 步骤 {stepIdx + 1}/{total - 1}</p>
        <h1 className="font-display text-xl font-bold tracking-tight text-foreground">{current.title}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{current.question}</p>
      </header>

      {/* 进度条 */}
      <div className="flex gap-1">
        {Array.from({ length: total - 1 }).map((_, i) => (
          <span key={i} className={`h-1 flex-1 ${i <= stepIdx ? "bg-track-design" : "bg-border"}`} />
        ))}
      </div>

      {current.type === "text" ? (
        <Textarea
          rows={4}
          value={String(answers[current.field] ?? "")}
          onChange={(e) => setText(current.field, e.target.value)}
          placeholder={current.placeholder}
          className="hairline bg-card"
        />
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {(current.options ?? []).map((o) => {
            const active = current.type === "choice"
              ? answers[current.field] === o.id
              : Array.isArray(answers[current.field]) && (answers[current.field] as string[]).includes(o.id);
            return (
              <button
                key={o.id}
                type="button"
                onClick={() => (current.type === "choice" ? setChoice(current.field, o.id) : toggleMulti(current.field, o.id))}
                className={`hairline bg-card p-4 text-left transition-colors ${active ? "border-track-design" : "hover:border-track-design"}`}
              >
                <div className="flex items-center gap-2">
                  <span className={`flex h-4 w-4 shrink-0 items-center justify-center border ${active ? "border-track-design bg-track-design/20 text-track-design" : "border-border"}`}>
                    {active && <Check className="h-3 w-3" />}
                  </span>
                  <span className="font-mono text-sm font-semibold text-foreground">{o.name}</span>
                </div>
                {o.description && <p className="mt-1 pl-6 text-xs text-muted-foreground">{o.description}</p>}
              </button>
            );
          })}
        </div>
      )}

      <div className="flex items-center gap-2">
        <Button variant="outline" onClick={prev}><ArrowLeft className="h-4 w-4" /> 上一步</Button>
        <Button onClick={next} disabled={!canNext()}>下一步 <ArrowRight className="h-4 w-4" /></Button>
        {current.required && <span className="font-mono text-xs text-muted-foreground">* 必填</span>}
      </div>
    </div>
  );
}
