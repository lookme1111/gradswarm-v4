import { Link } from "@tanstack/react-router";
import {
  LayoutDashboard, MessagesSquare, Workflow, FolderTree, ShieldCheck, FileText,
  Cpu, Bot, Puzzle, ShieldAlert, ScrollText, Settings2, Circle,
  Library, Search, Package,
} from "lucide-react";
import { cn } from "@/lib/utils";

type Item = {
  label: string;
  en: string;
  icon: React.ReactNode;
  to?: string;
  href?: string;
  hint?: string;
};

const FEATURES: Item[] = [
  { label: "仪表盘", en: "dashboard", icon: <LayoutDashboard className="h-4 w-4" />, to: "/" },
  { label: "选题对话", en: "wizard", icon: <MessagesSquare className="h-4 w-4" />, to: "/wizard" },
  { label: "选题库", en: "topics", icon: <Library className="h-4 w-4" />, to: "/topics" },
  { label: "过程图", en: "flow", icon: <Workflow className="h-4 w-4" />, to: "/flow" },
  { label: "文献发现", en: "discover", icon: <Search className="h-4 w-4" />, to: "/discover" },
  { label: "事实源", en: "source", icon: <FolderTree className="h-4 w-4" />, to: "/source" },
  { label: "核验", en: "verify", icon: <ShieldCheck className="h-4 w-4" />, to: "/verify" },
  { label: "论文", en: "thesis", icon: <FileText className="h-4 w-4" />, to: "/thesis" },
  { label: "产物中心", en: "artifacts", icon: <Package className="h-4 w-4" />, to: "/artifacts" },
];

const SYSTEM: Item[] = [
  { label: "LLM 模型", en: "llm", icon: <Cpu className="h-4 w-4" />, href: "/#settings/models" },
  { label: "智能体", en: "agent", icon: <Bot className="h-4 w-4" />, href: "/#settings/agents" },
  { label: "技能", en: "skill", icon: <Puzzle className="h-4 w-4" />, href: "/#settings/skills" },
  { label: "拦截规则", en: "gates", icon: <ShieldAlert className="h-4 w-4" />, to: "/gates" },
  { label: "运行日志", en: "logs", icon: <ScrollText className="h-4 w-4" />, to: "/logs" },
  { label: "系统配置", en: "config", icon: <Settings2 className="h-4 w-4" />, href: "/#settings/appearance" },
];

function Row({ item }: { item: Item }) {
  const cls =
    "group flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-sm text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground";
  const active = "bg-track-design/10 text-track-design hover:bg-track-design/10 hover:text-track-design";
  const inner = (
    <>
      <span className="shrink-0 opacity-80">{item.icon}</span>
      <span className="min-w-0 flex-1 truncate">{item.label}</span>
      <span className="label-tag hidden text-[0.55rem] group-hover:block">{item.en}</span>
    </>
  );
  if (item.href) {
    return <a href={item.href} className={cls}>{inner}</a>;
  }
  return (
    <Link to={item.to!} className={cls} activeProps={{ className: cn(cls, active) }}
      activeOptions={{ exact: item.to === "/" }}>
      {inner}
    </Link>
  );
}

function Group({ title, items }: { title: string; items: Item[] }) {
  return (
    <div>
      <p className="label-tag px-2.5 pb-1.5 pt-1">{title}</p>
      <div className="space-y-0.5">{items.map((it) => <Row key={it.label} item={it} />)}</div>
    </div>
  );
}

export function Sidebar({ activeStage }: { activeStage?: string }) {
  return (
    <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-border bg-card lg:flex">
      <Link to="/" className="flex shrink-0 items-center gap-2.5 border-b border-border px-4 py-4">
        <span className="flex h-8 w-8 items-center justify-center border border-track-design font-mono text-sm font-bold text-track-design">
          gs
        </span>
        <span className="flex flex-col leading-none">
          <span className="font-display text-lg font-bold tracking-tight text-foreground">gradswarm</span>
          <span className="label-tag mt-0.5">毕设双轨工作台</span>
        </span>
      </Link>

      <nav className="min-h-0 flex-1 space-y-5 overflow-y-auto px-2 py-3">
        <Group title="功能" items={FEATURES} />
        <Group title="系统" items={SYSTEM} />
      </nav>

      <div className="shrink-0 border-t border-border px-4 py-3">
        <p className="font-mono text-[0.62rem] text-muted-foreground">
          <Circle className={cn("mr-1 inline h-1.5 w-1.5", activeStage ? "fill-success text-success" : "fill-muted-foreground text-muted-foreground")} />
          本地运行 · 127.0.0.1:8765
        </p>
        <p className="mt-1 font-mono text-[0.6rem] text-muted-foreground">单机 · 无云端依赖</p>
      </div>
    </aside>
  );
}
