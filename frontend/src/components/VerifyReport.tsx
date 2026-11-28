import { useEffect, useMemo, useState } from "react";
import { Link } from "@tanstack/react-router";
import { toast } from "sonner";
import { ShieldCheck, ShieldAlert, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useRun } from "@/lib/store";
import { verifyProject, crossrefLookup } from "@/lib/verify";
import { EmptyState } from "@/components/EmptyState";
import { LiteratureSearch } from "@/components/LiteratureSearch";
import { getRun, listRuns } from "@/lib/api";
import { adaptProject } from "@/lib/adapter";
import type { Citation, ProjectJson } from "@/types";

interface LookupState {
  loading: boolean;
  exists: boolean | null;
  title?: string;
  note: string;
}

const ANCHORS = [
  { id: "overview", label: "概览" },
  { id: "gates", label: "闸门" },
  { id: "trace", label: "溯源" },
  { id: "placeholder", label: "占位" },
  { id: "citations", label: "引用" },
];

function ExistsBadge({ exists }: { exists: boolean | null }) {
  if (exists === true) {
    return (
      <span className="inline-flex items-center gap-1 border border-success/40 bg-success/10 px-2 py-1 font-mono text-xs text-success">
        exists=true · 已核验
      </span>
    );
  }
  if (exists === false) {
    return (
      <span className="inline-flex items-center gap-1 border border-destructive/40 bg-destructive/10 px-2 py-1 font-mono text-xs text-destructive">
        exists=false · 不存在
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 border border-border bg-secondary px-2 py-1 font-mono text-xs text-muted-foreground">
      exists=null · 待核验
    </span>
  );
}

function Stat({ label, value, tone }: { label: string; value: string; tone: "ok" | "bad" | "warn" | "neutral" }) {
  const color =
    tone === "ok" ? "text-success" : tone === "bad" ? "text-destructive" : tone === "warn" ? "text-warning" : "text-foreground";
  return (
    <div className="hairline bg-card p-3 sm:p-4">
      <p className="label-tag mb-1.5">{label}</p>
      <p className={`font-mono text-xl font-bold sm:text-2xl ${color}`}>{value}</p>
    </div>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return <h2 className="label-tag mb-3 border-b border-border pb-2">{children}</h2>;
}

export function VerifyReport() {
  const { project } = useRun();
  // 核验页可以切到任意一次运行：不同 run 的 claim/闸门差别很大，只认当前缓存会误导
  const [runs, setRuns] = useState<{ run_id: string; stage?: string; mtime?: number; has_project?: boolean }[]>([]);
  const [sel, setSel] = useState(() => new URLSearchParams(window.location.search).get("run") || "");
  const [loaded, setLoaded] = useState<ProjectJson | null>(null);

  useEffect(() => {
    listRuns()
      .then((res) => setRuns((res.runs ?? []).filter((r) => r.has_project)))
      .catch(() => { /* 后端没起就只用当前缓存 */ });
  }, []);

  useEffect(() => {
    const current = project?.meta?.run_id ?? "";
    if (!sel) setSel(current);
  }, [project, sel]);

  useEffect(() => {
    if (!sel) { setLoaded(null); return; }
    if (sel === (project?.meta?.run_id ?? "")) { setLoaded(null); return; }
    let alive = true;
    getRun(sel)
      .then((raw) => { if (alive) setLoaded(adaptProject(raw)); })
      .catch(() => { if (alive) setLoaded(null); });
    return () => { alive = false; };
  }, [sel, project]);

  const view = loaded ?? project;
  const result = useMemo(() => (view ? verifyProject(view) : null), [view]);
  const [lookups, setLookups] = useState<Record<string, LookupState>>({});
  const [active, setActive] = useState("overview");

  useEffect(() => {
    if (!result) return;
    const els = ANCHORS
      .map((a) => document.getElementById(`verify-${a.id}`))
      .filter(Boolean) as HTMLElement[];
    if (els.length === 0) return;
    // 页顶恒定首项；其余落点按「最后一个顶边越过视口 40% 线的区块」回算，避免交叉事件顺序造成高亮跳变
    const pick = () => {
      if (window.scrollY < 8) {
        setActive(ANCHORS[0].id);
        return;
      }
      const band = window.innerHeight * 0.4;
      let cur = els[0].id;
      for (const el of els) if (el.getBoundingClientRect().top <= band) cur = el.id;
      setActive(cur.replace("verify-", ""));
    };
    const obs = new IntersectionObserver(pick, { rootMargin: "-40% 0px -55% 0px", threshold: 0 });
    els.forEach((el) => obs.observe(el));
    pick();
    return () => obs.disconnect();
  }, [result]);

  if (!view || !result) {
    return (
      <EmptyState
        icon={<Search className="h-10 w-10" aria-hidden />}
        title="尚无事实源可核验"
        description="请先在工作台运行一次流水线，生成 project.json 后再回到本页。"
        action={
          <Button asChild variant="outline">
            <Link to="/">返回工作台运行</Link>
          </Button>
        }
      />
    );
  }

  const passedGates = result.gateResults.filter((g) => g.status === "passed").length;
  const pass = result.exitCode === 0;

  const effective = (c: Citation) => {
    const l = lookups[c.id];
    const done = l && !l.loading;
    return {
      exists: done ? l.exists : c.exists,
      note: done ? l.note : c.note,
      title: done ? l.title : undefined,
      loading: l?.loading ?? false,
    };
  };

  const handleVerify = async (c: Citation) => {
    setLookups((s) => ({ ...s, [c.id]: { loading: true, exists: c.exists, note: c.note } }));
    const r = await crossrefLookup(c.doi);
    setLookups((s) => ({ ...s, [c.id]: { loading: false, exists: r.exists, title: r.title, note: r.note } }));
    if (r.exists === true) toast.success(`Crossref 条目页可达：${c.doi}`);
    else if (r.exists === false) toast.error(`Crossref 未收录：${c.doi}`);
    else toast.warning(r.note);
  };

  return (
    <div className="space-y-5">
      <header className="reveal hairline bg-card p-4 sm:p-5">
        <p className="label-tag mb-2">verify · 学术诚信的执行机构</p>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <h1 className="font-display text-xl font-bold tracking-tight text-foreground sm:text-2xl">核验报告</h1>
          {runs.length > 0 && (
            <label className="flex items-center gap-2 font-mono text-xs text-muted-foreground">
              RUN
              <select
                value={sel}
                onChange={(e) => setSel(e.target.value)}
                className="hairline max-w-[16rem] bg-background px-2 py-1 font-mono text-xs text-foreground"
                aria-label="选择要核验的运行"
              >
                {runs.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.run_id} · {r.stage || "?"}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <p className="mt-2 max-w-3xl text-sm text-muted-foreground">
          逐条解析 claim 溯源、拦截占位与编造、核验引用存在性。宁可空缺标 TODO-待填，不可造假。
        </p>
      </header>

      <nav
        className="reveal page-sticky -mx-1 flex gap-1 overflow-x-auto border-b border-border bg-card/95 px-1 py-2 backdrop-blur"
        aria-label="核验报告章节导航"
        data-reveal-delay="80"
      >
        {ANCHORS.map((a) => (
          <a
            key={a.id}
            href={`#verify-${a.id}`}
            className={`shrink-0 border px-2.5 py-1 font-mono text-xs transition-colors ${
              active === a.id
                ? "border-track-design bg-track-design/10 text-track-design"
                : "border-border text-muted-foreground hover:border-track-design hover:text-track-design"
            }`}
          >
            {a.label}
          </a>
        ))}
      </nav>

      {/* 概览：结论印章 + 统计卡片 */}
      <section id="verify-overview" className="reveal page-scroll-mt space-y-4" data-reveal-delay="100">
        <div className="flex items-center gap-4">
          <div
            className={`animate-stamp inline-flex items-center gap-3 border-2 px-6 py-4 font-display text-xl font-bold tracking-wide ${
              pass ? "border-success text-success" : "border-destructive text-destructive"
            }`}
          >
            {pass ? <ShieldCheck className="h-7 w-7" aria-hidden /> : <ShieldAlert className="h-7 w-7" aria-hidden />}
            {pass ? "EXIT 0 · 全通过" : `EXIT ${result.exitCode} · 有 blocker`}
          </div>
          <p className="hidden text-sm text-muted-foreground sm:block">
            {pass ? "8 道闸门全部放行，数字可溯源，可进入交付。" : "存在拦截项，编排器已停机，详见下方清单。"}
          </p>
        </div>

        {/* 统计卡片 */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
        <Stat
          label="claim 解析"
          value={`${result.claimsResolved}/${result.claimsTotal}`}
          tone={result.claimsTotal > 0 && result.claimsResolved === result.claimsTotal ? "ok" : "bad"}
        />
        <Stat label="溯源问题" value={`${result.traceIssues.length}`} tone={result.traceIssues.length ? "bad" : "ok"} />
        <Stat label="占位拦截" value={`${result.placeholderIssues.length}`} tone={result.placeholderIssues.length ? "warn" : "ok"} />
        <Stat label="引用待核验" value={`${result.citationPending}`} tone={result.citationPending ? "warn" : "ok"} />
        <Stat label="闸门通过" value={`${passedGates}/8`} tone={passedGates === 8 ? "ok" : "bad"} />
        </div>
      </section>

      {/* 闸门网格 */}
      <section id="verify-gates" className="reveal page-scroll-mt" data-reveal-delay="120">
        <SectionTitle>8 道闸门</SectionTitle>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {result.gateResults.map((g) => {
            const tone =
              g.status === "passed"
                ? "border-success/40 text-success"
                : g.status === "failed"
                  ? "border-destructive/40 text-destructive"
                  : "border-border text-muted-foreground";
            const label = g.status === "passed" ? "通过" : g.status === "failed" ? "拦截" : "待跑";
            return (
              <div key={g.id} className={`hairline bg-card p-3 ${tone}`}>
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs uppercase">{g.id}</span>
                  <span className="font-mono text-xs">{label}</span>
                </div>
                <p className="mt-1 text-sm text-foreground">{g.label}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* blockers */}
      {result.blockers.length > 0 && (
        <section>
          <SectionTitle>blockers · 阻断项</SectionTitle>
          <ul className="space-y-2">
            {result.blockers.map((b, i) => (
              <li key={i} className="hairline flex items-start gap-2 border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
                <span>{b}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* 溯源问题 */}
      <section id="verify-trace" className="reveal page-scroll-mt">
        <SectionTitle>数字溯源 · check_traceability</SectionTitle>
        {result.traceIssues.length === 0 ? (
          <p className="hairline bg-card p-3 text-sm text-success">溯源问题 0 条，全部 claim 指向真实需求 / 模块 / 接口 / 产物 / 指标 / 运行 / 实验 / 引用节点。</p>
        ) : (
          <ul className="space-y-2">
            {result.traceIssues.map((t) => (
              <li key={t.claim} className="hairline bg-card flex items-start gap-3 p-3 text-sm">
                <span className="font-mono text-track-design">{t.claim}</span>
                <span className="text-muted-foreground">{t.reason}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* 占位拦截 */}
      <section id="verify-placeholder" className="reveal page-scroll-mt">
        <SectionTitle>占位拦截 · 守卫</SectionTitle>
        {result.placeholderIssues.length === 0 ? (
          <p className="hairline bg-card p-3 text-sm text-success">无残留占位标记、无占位单位、无模板套话。</p>
        ) : (
          <ul className="space-y-2">
            {result.placeholderIssues.map((p, i) => {
              const isTodo = p.message.includes("TODO-待填");
              return (
                <li
                  key={i}
                  className={`hairline bg-card flex flex-col gap-1 p-3 text-sm sm:flex-row sm:items-center sm:justify-between ${
                    isTodo ? "border-warning/40" : "border-destructive/40"
                  }`}
                >
                  <div className="flex items-start gap-3">
                    <span className="font-mono text-xs text-muted-foreground">{p.location}</span>
                    <span className={isTodo ? "text-warning" : "text-destructive"}>{p.message}</span>
                  </div>
                  {isTodo && <span className="font-mono text-xs text-warning">执行失败留空 · 非造假</span>}
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {/* 引用核验 */}
      <section id="verify-citations" className="reveal page-scroll-mt">
        <SectionTitle>引用存在性核验 · Crossref / DataCite</SectionTitle>
        <div className="space-y-3">
          {view.thesis.citations.map((c) => {
            const eff = effective(c);
            return (
              <div key={c.id} className="hairline bg-card flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium text-foreground">{c.title}</p>
                  <p className="mt-0.5 font-mono text-xs text-muted-foreground">
                    {c.authors} · {c.year} · DOI {c.doi}
                  </p>
                  {eff.title && <p className="mt-0.5 truncate text-xs text-success">Crossref 标题：{eff.title}</p>}
                  <p className="mt-1 text-xs text-muted-foreground">{eff.note}</p>
                </div>
                <div className="flex shrink-0 items-center gap-3">
                  <ExistsBadge exists={eff.exists} />
                  <Button size="sm" variant="outline" disabled={eff.loading} onClick={() => handleVerify(c)}>
                    {eff.loading ? "核验中…" : "核验"}
                  </Button>
                </div>
              </div>
            );
          })}
        </div>
        <p className="mt-3 text-xs text-muted-foreground">
          演示 DOI 为占位，真实 DOI 经 Crossref 条目页可达才标 exists=true；仅站点根可达或网络不可达时降级 exists=null「待核验」，不伪装通过。
        </p>
        <div className="mt-5 border-t border-border pt-4">
          <SectionTitle>检索真实文献 · Crossref / arXiv</SectionTitle>
          <LiteratureSearch />
        </div>
      </section>
    </div>
  );
}
