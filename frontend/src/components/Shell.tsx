import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "@tanstack/react-router";
import { Settings2, Sun, Moon } from "lucide-react";
import { useRun } from "@/lib/store";
import type { Phase } from "@/types";
import { cn } from "@/lib/utils";
import { SettingsDialog } from "@/components/SettingsDialog";
import { Sidebar } from "@/components/Sidebar";
import { applyTheme, getTheme, type Theme } from "@/lib/theme";

const NAV = [
  { to: "/", label: "工作台", en: "workbench" },
  { to: "/wizard", label: "选题向导", en: "wizard" },
  { to: "/source", label: "事实源", en: "source" },
  { to: "/verify", label: "核验", en: "verify" },
  { to: "/thesis", label: "论文", en: "thesis" },
] as const;

const PHASE_META: Record<Phase, { label: string; cls: string; dot: string }> = {
  idle: { label: "待命", cls: "text-muted-foreground border-border", dot: "bg-muted-foreground" },
  running: { label: "运行中", cls: "text-warning border-warning animate-pulse-node", dot: "bg-warning" },
  done: { label: "已完成", cls: "text-success border-success", dot: "bg-success" },
  blocked: { label: "已拦截", cls: "text-destructive border-destructive", dot: "bg-destructive" },
};

const BOUNDARIES = [
  "mock 前端离线演示",
  "live 需先配置模型 key",
  "密钥仅存本地 .env",
  "引用联网核验·降级待核验",
];

function StatusItem({ label, value, valueCls }: { label: string; value: string; valueCls?: string }) {
  return (
    <span className="inline-flex items-baseline gap-1.5 whitespace-nowrap">
      <span className="label-tag">{label}</span>
      <span className={cn("font-mono text-xs text-foreground", valueCls)}>{value}</span>
    </span>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const { phase, exitCode, elapsedMs, config, gates, project } = useRun();
  const pm = PHASE_META[phase];
  const passed = gates.filter((g) => g.status === "passed").length;
  const headerRef = useRef<HTMLElement>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState("models");
  const [theme, setTheme] = useState<Theme>("dark");

  useEffect(() => { setTheme(getTheme()); }, []);

  // 深链：#settings 打开设置，#settings/skills 直接落到技能页
  useEffect(() => {
    const applyHash = () => {
      const h = window.location.hash.replace(/^#/, "");
      if (!h.startsWith("settings")) return;
      const sub = h.split("/")[1];
      setSettingsTab(sub || "models");
      setSettingsOpen(true);
    };
    applyHash();
    window.addEventListener("hashchange", applyHash);
    return () => window.removeEventListener("hashchange", applyHash);
  }, []);

  const toggleTheme = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    applyTheme(next);
    setTheme(next);
  };

  // 状态条换行会改变导航实际高度，实测写回 token，供页内常驻条/锚点偏移消费
  useEffect(() => {
    const el = headerRef.current;
    if (!el) return;
    const sync = () => document.documentElement.style.setProperty("--shell-header-h", `${el.offsetHeight}px`);
    sync();
    const ro = new ResizeObserver(sync);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  return (
    <div className="min-h-screen bg-background text-foreground lg:flex">
      {/* 左侧分组导航：功能 / 系统（对齐 ARTEX 的信息架构） */}
      <Sidebar activeStage={project ? project.meta?.run_id : undefined} />

      <div className="flex min-h-screen min-w-0 flex-1 flex-col">
      {/* 顶部固定导航 + 运行状态条 */}
      <header ref={headerRef} className="sticky top-0 z-50 border-b border-border bg-card/80 backdrop-blur">
        <div className="mx-auto flex h-14 w-full max-w-7xl items-center gap-4 px-4 sm:px-6">
          <Link to="/" className="flex shrink-0 items-center gap-2.5 lg:hidden">
            <span className="flex h-8 w-8 items-center justify-center border border-track-design font-mono text-sm font-bold text-track-design">
              gs
            </span>
            <span className="flex flex-col leading-none">
              <span className="font-display text-lg font-bold tracking-tight text-foreground">gradswarm</span>
              <span className="label-tag mt-0.5">毕设双轨工作台</span>
            </span>
          </Link>

          <nav className="ml-auto flex min-w-0 items-center gap-1 overflow-x-auto sm:gap-2 lg:hidden">
            {NAV.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                className="group flex shrink-0 flex-col items-center border-b-2 border-transparent px-2.5 py-2 text-sm text-muted-foreground transition-colors hover:text-foreground sm:px-3"
                activeProps={{ className: "border-track-design bg-track-design/10 text-track-design hover:text-track-design" }}
                activeOptions={{ exact: item.to === "/" }}
              >
                <span className="font-medium">{item.label}</span>
                <span className="label-tag hidden text-[0.55rem] group-hover:text-inherit sm:block">{item.en}</span>
              </Link>
            ))}
          </nav>

          {/* 右上角工具区：设置 / 明暗 / 账户 */}
          <div className="ml-auto flex shrink-0 items-center gap-2 pl-1 lg:ml-auto">
            <button
              type="button"
              className="tool-btn"
              data-active={settingsOpen ? "true" : "false"}
              onClick={() => setSettingsOpen(true)}
              title="设置 · 模型 / 技能 / 智能体 / 外观"
              aria-label="打开设置"
            >
              <Settings2 className="h-4 w-4" />
            </button>
            <button
              type="button"
              className="tool-btn"
              onClick={toggleTheme}
              title={theme === "dark" ? "切换到亮色" : "切换到暗色"}
              aria-label="切换主题"
            >
              {theme === "dark" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
            </button>
            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              className="flex h-9 w-9 items-center justify-center rounded-full border border-border bg-secondary font-mono text-sm text-foreground transition-colors hover:border-track-design"
              title="本地账户 · 设置"
              aria-label="账户设置"
            >
              A
            </button>
          </div>
        </div>

        {/* 运行状态条 */}
        <div className="border-t border-border bg-background/60">
          <div className="mx-auto flex w-full max-w-7xl flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2 sm:gap-x-5 sm:px-6">
            <span className={cn("inline-flex shrink-0 items-center gap-1.5 border px-2 py-0.5 font-mono text-xs", pm.cls)}>
              <span className={cn("h-1.5 w-1.5 rounded-full", pm.dot)} />
              {pm.label}
            </span>
            {exitCode !== null && (
              <StatusItem
                label="exit"
                value={String(exitCode)}
                valueCls={exitCode === 0 ? "text-success" : "text-destructive"}
              />
            )}
            <StatusItem label="耗时" value={`${(elapsedMs / 1000).toFixed(1)}s`} />
            <StatusItem label="mode" value={project?.meta?.mode ?? config.tier} valueCls="text-track-design" />
            <StatusItem label="seed" value={String(project?.meta?.seed ?? config.seed)} />
            <StatusItem
              label="闸门"
              value={`${passed}/8`}
              valueCls={passed === 8 ? "text-success" : phase === "blocked" ? "text-destructive" : undefined}
            />
            {project && (
              <span className="ml-auto hidden shrink-0 font-mono text-xs text-muted-foreground lg:inline">
                runs/{project.meta.run_id}/project.json
              </span>
            )}
          </div>
        </div>
      </header>

      {/* 内容区 */}
      <main className="relative">
        <div className="glow-top pointer-events-none absolute inset-x-0 top-0 h-64" aria-hidden />
        <div className="relative">{children}</div>
      </main>

      {/* 页脚边界声明 */}
      <footer className="hairline mx-auto mt-10 w-full max-w-7xl border-x-0 border-b-0 px-4 py-6 sm:px-6">
        <details className="group">
          <summary className="label-tag mb-2 cursor-pointer list-none lg:hidden">
            当前边界 · 必须先知道 <span className="inline-block transition-transform group-open:rotate-90">▸</span>
          </summary>
          <p className="label-tag mb-2 hidden lg:block">当前边界 · 必须先知道</p>
          <ul className="hidden flex-wrap gap-x-4 gap-y-1.5 group-open:flex lg:flex">
            {BOUNDARIES.map((b) => (
              <li key={b} className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
                <span className="h-1 w-1 bg-track-thesis" />
                {b}
              </li>
            ))}
          </ul>
        </details>
        <p className="mt-3 font-mono text-[0.65rem] text-muted-foreground">
          单一事实源 · 设计轨写 design.* · 论文轨只读 thesis.* · 宁可空缺不可造假
        </p>
      </footer>

      <SettingsDialog open={settingsOpen} onOpenChange={setSettingsOpen} initialTab={settingsTab} />
      </div>
    </div>
  );
}
