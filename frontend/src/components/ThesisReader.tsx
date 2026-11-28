import { useEffect, useState } from "react";
import { Link } from "@tanstack/react-router";
import {
  ArrowLeft, BookOpen, Braces, FileDown, FileText, Library,
  MessageSquareWarning, ShieldQuestion,
} from "lucide-react";
import { useRun, SCHOOLS } from "@/lib/store";
import { resolveClaim, renderThesisMd, renderThesisTex, download } from "@/lib/verify";
import { EmptyState } from "@/components/EmptyState";
import type { ProjectJson, ReviewIssue } from "@/types";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

// 内联：把段落里的 {{claim:Cx}} 渲染成可点击溯源芯片
function Paragraph({ project, text, onSelect }: {
  project: ProjectJson; text: string; onSelect: (id: string) => void;
}) {
  const parts = text.split(/(\{\{claim:C\d+\}\})/g);
  return (
    <p className="text-sm leading-7 text-foreground">
      {parts.map((part, i) => {
        const m = part.match(/^\{\{claim:(C\d+)\}\}$/);
        if (m) {
          const id = m[1];
          const r = resolveClaim(project, id);
          return (
            <button
              key={i} type="button" className="claim-chip mx-0.5"
              data-ok={String(r.ok)} title={r.sourceLabel}
              onClick={() => onSelect(id)}
            >
              {id}
            </button>
          );
        }
        return <span key={i}>{part}</span>;
      })}
    </p>
  );
}

function SeverityBadge({ severity }: { severity: ReviewIssue["severity"] }) {
  const cls =
    severity === "blocker" ? "border-destructive text-destructive"
    : severity === "major" ? "border-warning text-warning"
    : "border-border text-muted-foreground";
  return <Badge variant="outline" className={`font-mono text-[0.65rem] ${cls}`}>{severity}</Badge>;
}

function ExistsBadge({ exists }: { exists: boolean | null }) {
  if (exists === true) return <Badge variant="outline" className="border-success text-success font-mono text-[0.65rem]">已核验</Badge>;
  if (exists === false) return <Badge variant="outline" className="border-destructive text-destructive font-mono text-[0.65rem]">不存在</Badge>;
  return <Badge variant="outline" className="border-warning text-warning font-mono text-[0.65rem]">待核验</Badge>;
}

export function ThesisReader() {
  const { project, phase } = useRun();
  const [selected, setSelected] = useState<string | null>(null);
  const [activeChapter, setActiveChapter] = useState<string | null>(null);

  useEffect(() => {
    const chs = project?.thesis.chapters ?? [];
    if (chs.length === 0) return;
    const els = chs
      .map((c) => document.getElementById(`chapter-${c.id}`))
      .filter(Boolean) as HTMLElement[];
    if (els.length === 0) return;
    // 交叉事件只作触发器，落点按「最后一个顶边越过视口 45% 线的章节」回算，顶部无交叉时兜底首章
    const pick = () => {
      if (window.scrollY < 8) {
        setActiveChapter(chs[0].id);
        return;
      }
      const band = window.innerHeight * 0.45;
      let cur = els[0].id;
      for (const el of els) if (el.getBoundingClientRect().top <= band) cur = el.id;
      setActiveChapter(cur.replace("chapter-", ""));
    };
    const obs = new IntersectionObserver(pick, { rootMargin: "-45% 0px -50% 0px", threshold: 0 });
    els.forEach((el) => obs.observe(el));
    pick();
    return () => obs.disconnect();
  }, [project]);

  if (!project || project.thesis.chapters.length === 0) {
    return (
      <EmptyState
        icon={<BookOpen className="h-10 w-10" aria-hidden />}
        title="论文轨尚未产出"
        description={
          phase === "blocked"
            ? "g5 拦截：指标无真值，论文轨未放行，不编造章节。"
            : "请先在工作台运行流水线，writer 将按学校模板成章并挂 claim 标记。"
        }
        action={
          <Link to="/" className="inline-flex items-center gap-1.5 font-mono text-sm text-track-design hover:underline">
            <ArrowLeft className="h-4 w-4" /> 返回工作台
          </Link>
        }
      />
    );
  }

  const school = SCHOOLS.find((s) => s.id === project.config.school)?.name ?? project.config.school;
  const citLabel = project.config.citation === "gbt7714" ? "GB/T 7714" : "APA";
  const sel = selected ? resolveClaim(project, selected) : null;
  const { chapters, review, defense, citations } = project.thesis;

  return (
    <div className="space-y-5">
      <header className="reveal hairline bg-card p-4 sm:p-5">
        <p className="label-tag mb-1.5">thesis track · read-only source of truth</p>
        <h1 className="font-display text-xl font-bold tracking-tight text-foreground sm:text-2xl">
          {project.design.scope.title}
        </h1>
        <div className="mt-2 flex flex-wrap items-center gap-2 font-mono text-xs text-muted-foreground">
          <Badge variant="outline" className="border-track-thesis text-track-thesis">{school}</Badge>
          <Badge variant="outline" className="border-border text-muted-foreground">{citLabel}</Badge>
          <Badge variant="outline" className="border-border text-muted-foreground">mode {project.meta.mode}</Badge>
          <span>seed={project.meta.seed}</span>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button variant="outline" size="sm" className="font-mono" onClick={() => download("thesis.md", renderThesisMd(project))}>
            <FileText className="h-4 w-4" /> thesis.md
          </Button>
          <Button variant="outline" size="sm" className="font-mono" onClick={() => download("thesis.tex", renderThesisTex(project))}>
            <FileDown className="h-4 w-4" /> thesis.tex
          </Button>
          <Button variant="outline" size="sm" className="font-mono" onClick={() => download("project.json", JSON.stringify(project, null, 2), "application/json")}>
            <Braces className="h-4 w-4" /> project.json
          </Button>
        </div>
        <p className="mt-3 text-xs text-muted-foreground">
          docx/pdf 需 CLI xelatex 排版，Web 端提供 md/tex 草稿；封面学校/学院/姓名/学号/指导教师/答辩日期一律占位，本人据实填写。
        </p>
      </header>

      <Tabs defaultValue="thesis" className="reveal w-full" data-reveal-delay="120">
        <TabsList className="page-sticky flex h-auto w-full justify-start gap-1 overflow-x-auto bg-secondary p-1 [&>*]:shrink-0">
          <TabsTrigger value="thesis" className="font-mono text-xs"><BookOpen className="mr-1 h-3.5 w-3.5" />论文</TabsTrigger>
          <TabsTrigger value="review" className="font-mono text-xs"><MessageSquareWarning className="mr-1 h-3.5 w-3.5" />评审</TabsTrigger>
          <TabsTrigger value="defense" className="font-mono text-xs"><ShieldQuestion className="mr-1 h-3.5 w-3.5" />答辩</TabsTrigger>
          <TabsTrigger value="refs" className="font-mono text-xs"><Library className="mr-1 h-3.5 w-3.5" />参考文献</TabsTrigger>
        </TabsList>

        <TabsContent value="thesis" className="mt-4 space-y-4">
          <nav
            className="page-sticky-2 -mx-1 flex gap-1 overflow-x-auto border-b border-border bg-card/95 px-1 py-2 backdrop-blur"
            aria-label="论文章节目录"
          >
            {chapters.map((ch, i) => (
              <a
                key={ch.id}
                href={`#chapter-${ch.id}`}
                className={`shrink-0 border px-2.5 py-1 font-mono text-xs transition-colors ${
                  activeChapter === ch.id
                    ? "border-track-thesis bg-track-thesis/10 text-track-thesis"
                    : "border-border text-muted-foreground hover:border-track-thesis hover:text-track-thesis"
                }`}
              >
                {i + 1} · {ch.title}
              </a>
            ))}
          </nav>
          {chapters.map((ch) => (
            <article key={ch.id} id={`chapter-${ch.id}`} className="hairline bg-card p-4 page-scroll-mt-2 sm:p-5">
              <h2 className="font-display text-lg font-semibold text-track-thesis">{ch.title}</h2>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {ch.key_points.map((kp) => (
                  <span key={kp} className="label-tag border border-border px-1.5 py-0.5">{kp}</span>
                ))}
              </div>
              <div className="reading-col mt-4 space-y-4">
                {ch.sections.map((s) => (
                  <section key={s.heading}>
                    <h3 className="mb-1.5 font-mono text-sm font-semibold text-foreground">{s.heading}</h3>
                    <div className="space-y-2">
                      {s.paragraphs.map((para, i) => (
                        <Paragraph key={i} project={project} text={para} onSelect={setSelected} />
                      ))}
                    </div>
                  </section>
                ))}
              </div>
            </article>
          ))}
        </TabsContent>

        <TabsContent value="review" className="mt-4">
          <div className="hairline bg-card p-4 sm:p-5">
            <p className="text-sm text-foreground">{review.summary}</p>
            <div className="mt-4 space-y-3">
              {review.issues.length === 0 && <p className="text-sm text-muted-foreground">无评审意见。</p>}
              {review.issues.map((issue, i) => (
                <div key={i} className="hairline bg-secondary p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <SeverityBadge severity={issue.severity} />
                    <span className="font-mono text-xs text-muted-foreground">{issue.location}</span>
                  </div>
                  <p className="mt-1.5 text-sm text-foreground">{issue.message}</p>
                  <p className="mt-1 text-xs text-muted-foreground">建议：{issue.suggestion}</p>
                </div>
              ))}
            </div>
          </div>
        </TabsContent>

        <TabsContent value="defense" className="mt-4 space-y-3">
          {defense.length === 0 && <p className="hairline bg-card p-4 text-sm text-muted-foreground sm:p-5">答辩问题未生成。</p>}
          {defense.map((d, i) => (
            <div key={i} className="hairline bg-card p-4">
              <p className="font-display text-sm font-semibold text-foreground">Q{i + 1}. {d.question}</p>
              <p className="mt-1.5 text-sm leading-6 text-muted-foreground">{d.answer}</p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {d.evidence.map((id) => {
                  const r = resolveClaim(project, id);
                  return (
                    <button key={id} type="button" className="claim-chip" data-ok={String(r.ok)} onClick={() => setSelected(id)}>
                      {id}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </TabsContent>

        <TabsContent value="refs" className="mt-4">
          <div className="hairline bg-card p-4 sm:p-5">
            <ol className="space-y-3">
              {citations.map((c, i) => (
                <li key={c.id} className="text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-muted-foreground">[{i + 1}]</span>
                    <span className="text-foreground">{c.authors}. {c.title}. {c.year}.</span>
                    <ExistsBadge exists={c.exists} />
                  </div>
                  <p className="mt-0.5 font-mono text-xs text-muted-foreground">DOI: {c.doi}</p>
                  <p className="text-xs text-warning">{c.note}</p>
                </li>
              ))}
            </ol>
          </div>
        </TabsContent>
      </Tabs>

      <Dialog open={!!selected} onOpenChange={(o) => { if (!o) setSelected(null); }}>
        <DialogContent className="border-border bg-card">
          <DialogHeader>
            <DialogTitle className="font-mono text-track-design">claim {selected}</DialogTitle>
            <DialogDescription>数字溯源 · 每条事实指回真实 metric / run / experiment</DialogDescription>
          </DialogHeader>
          {sel && (
            <div className="space-y-3 text-sm">
              <p className="text-foreground">{sel.text}</p>
              <div className="hairline bg-secondary p-3 font-mono text-xs text-foreground">
                <div>value: {sel.value ?? "—"}</div>
                <div className="mt-1 text-muted-foreground">source: {sel.sourceLabel}</div>
              </div>
              <Badge variant="outline" className={sel.ok ? "border-success text-success" : "border-destructive text-destructive"}>
                {sel.ok ? "已溯源" : "无真值"}
              </Badge>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
