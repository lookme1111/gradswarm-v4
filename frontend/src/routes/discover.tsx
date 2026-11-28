import { createFileRoute } from "@tanstack/react-router";
import { Shell } from "@/components/Shell";
import { LiteratureSearch } from "@/components/LiteratureSearch";

export const Route = createFileRoute("/discover")({ component: DiscoverPage });

function DiscoverPage() {
  return (
    <Shell>
      <div className="mx-auto w-full max-w-4xl px-4 py-6 sm:px-6">
        <header className="mb-4">
          <p className="label-tag mb-1">discover · 文献发现</p>
          <h1 className="font-display text-xl font-bold tracking-tight text-foreground">找真实文献，别写编造的引用</h1>
          <p className="mt-1.5 text-sm text-muted-foreground">
            直连 CrossRef / arXiv / Semantic Scholar，返回标题、作者、年份、DOI；检索到的条目可以一键落库到
            当前 live 运行的 <code className="font-mono text-xs">thesis.citations</code>，论文里的引用就都有出处。
          </p>
        </header>
        <div className="hairline bg-card p-4">
          <LiteratureSearch />
        </div>
      </div>
    </Shell>
  );
}
