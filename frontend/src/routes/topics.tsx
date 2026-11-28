import { useCallback, useEffect, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { BookOpen, MessageSquarePlus, RefreshCw } from "lucide-react";
import { Shell } from "@/components/Shell";
import { getDomain, listDomains, listTopics, type DomainInfo } from "@/lib/api";

export const Route = createFileRoute("/topics")({ component: TopicsPage });

type TopicRow = { id: string; file: string; title: string; major: string; degree: string };

function TopicsPage() {
  const [topics, setTopics] = useState<TopicRow[]>([]);
  const [domains, setDomains] = useState<DomainInfo[]>([]);
  const [detail, setDetail] = useState<Record<string, { label?: string; count: number }>>({});
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const [t, d] = await Promise.all([listTopics(), listDomains()]);
      setTopics(t.topics);
      setDomains(d.domains);
      const entries = await Promise.all(
        d.domains.map(async (dom) => {
          try {
            const det = await getDomain(dom.id);
            return [dom.id, { label: det.label, count: det.skills?.length ?? 0 }] as const;
          } catch {
            return [dom.id, { count: 0 }] as const;
          }
        })
      );
      setDetail(Object.fromEntries(entries));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  return (
    <Shell>
      <div className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6">
        <header className="mb-5 flex flex-wrap items-end gap-3">
          <div>
            <p className="label-tag mb-1">topics · 选题库</p>
            <h1 className="font-display text-xl font-bold tracking-tight text-foreground">题录与方向域</h1>
            <p className="mt-1.5 text-sm text-muted-foreground">
              这里列的是本地 <code className="font-mono text-xs">topics/*.yaml</code> 与 <code className="font-mono text-xs">config/domains/*.yaml</code>
              的真实内容；选定一个方向再进「选题对话」生成自己的题目。
            </p>
          </div>
          <button type="button" onClick={() => void load()}
            className="ml-auto inline-flex items-center gap-1.5 border border-border px-2.5 py-1.5 font-mono text-xs text-muted-foreground hover:text-foreground">
            <RefreshCw className="h-3.5 w-3.5" /> 刷新
          </button>
        </header>

        {error && <p className="mb-3 font-mono text-xs text-destructive">{error}</p>}

        <section className="mb-5">
          <p className="label-tag mb-2">方向域 · {domains.length}</p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {domains.map((d) => (
              <div key={d.id} className="hairline bg-card p-3.5">
                <div className="flex items-center gap-2">
                  <BookOpen className="h-3.5 w-3.5 text-track-design" />
                  <p className="font-mono text-sm font-bold text-foreground">{d.label || d.name || d.id}</p>
                  <span className="label-tag ml-auto">{d.id}</span>
                </div>
                <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-muted-foreground">
                  {String(d.description ?? "（暂无描述）")}
                </p>
                <div className="mt-2 flex flex-wrap gap-1 font-mono text-[0.6rem] text-muted-foreground">
                  <span className="border border-border px-1">技能 {detail[d.id]?.count ?? 0}</span>
                  {detail[d.id]?.label && <span className="border border-border px-1">{detail[d.id]?.label}</span>}
                </div>
              </div>
            ))}
          </div>
        </section>

        <section>
          <div className="mb-2 flex items-center gap-2">
            <p className="label-tag">题录 · {topics.length}</p>
            <Link to="/wizard" className="ml-auto inline-flex items-center gap-1 border border-track-design px-2.5 py-1 font-mono text-xs text-track-design hover:bg-track-design/10">
              <MessageSquarePlus className="h-3.5 w-3.5" /> 新建题目
            </Link>
          </div>
          <div className="space-y-1.5">
            {topics.length === 0 && (
              <p className="hairline bg-card p-4 font-mono text-xs text-muted-foreground">还没有题录文件，去「选题对话」生成一个。</p>
            )}
            {topics.map((t) => (
              <div key={t.id} className="hairline flex flex-wrap items-center gap-x-3 gap-y-1 bg-card px-3.5 py-2.5">
                <span className="label-tag">{t.id}</span>
                <span className="min-w-0 flex-1 truncate font-mono text-sm text-foreground">{t.title}</span>
                <span className="font-mono text-[0.65rem] text-muted-foreground">{t.major} · {t.degree}</span>
                <span className="font-mono text-[0.6rem] text-muted-foreground">{t.file}</span>
              </div>
            ))}
          </div>
        </section>
      </div>
    </Shell>
  );
}
