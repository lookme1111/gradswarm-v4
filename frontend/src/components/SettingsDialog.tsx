import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Settings2, Cpu, Puzzle, Bot, Sun, Moon, Palette, X } from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ModelsPanel } from "@/components/ModelsPanel";
import { SkillsPanel, AgentsPanel } from "@/components/RegistrySettings";
import { applyTheme, getTheme, type Theme } from "@/lib/theme";
import { cn } from "@/lib/utils";

/**
 * 设置弹窗：自己用 portal + 固定定位实现，不套 Radix Dialog。
 * 之前套 Dialog 时整块内容在真实浏览器里被页面盖住（只露标题条），
 * 这里用显式 z-[1000] 的遮罩 + 居中面板，行为可预期，也省一层动画依赖。
 */
export function SettingsDialog({
  open, onOpenChange, initialTab = "models",
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  initialTab?: string;
}) {
  const [theme, setTheme] = useState<Theme>(() => getTheme());
  const [tab, setTab] = useState(initialTab);

  useEffect(() => {
    if (open) setTab(initialTab);
  }, [open, initialTab]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onOpenChange(false); };
    window.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { window.removeEventListener("keydown", onKey); document.body.style.overflow = prev; };
  }, [open, onOpenChange]);

  const pick = (t: Theme) => {
    applyTheme(t);
    setTheme(t);
  };

  if (!open) return null;

  return createPortal(
    <div className="fixed inset-0 z-[1000] flex items-start justify-center overflow-y-auto bg-black/70 p-4 sm:items-center sm:p-6">
      <button
        type="button"
        aria-label="关闭设置"
        className="absolute inset-0 h-full w-full cursor-default"
        onClick={() => onOpenChange(false)}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="设置"
        className="relative z-[1001] flex w-full max-w-4xl flex-col border border-border bg-card shadow-2xl"
      >
        <div className="flex shrink-0 items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div>
            <p className="flex items-center gap-2 font-display text-lg text-foreground">
              <Settings2 className="h-4 w-4 text-track-design" /> 设置
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              模型接入、技能约束、智能体与外观，全部保存在本地，刷新页面不丢。
            </p>
          </div>
          <button
            type="button"
            onClick={() => onOpenChange(false)}
            className="mt-1 shrink-0 border border-border p-1 text-muted-foreground transition-colors hover:border-track-design hover:text-track-design"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <Tabs value={tab} onValueChange={setTab} className="flex flex-col">
          <div className="shrink-0 border-b border-border px-5 py-3">
            <TabsList className="h-9 w-full justify-start gap-1 bg-secondary p-1 sm:w-auto">
              <TabsTrigger value="models" className="gap-1.5 font-mono text-xs">
                <Cpu className="h-3.5 w-3.5" /> 模型接入
              </TabsTrigger>
              <TabsTrigger value="skills" className="gap-1.5 font-mono text-xs">
                <Puzzle className="h-3.5 w-3.5" /> 技能
              </TabsTrigger>
              <TabsTrigger value="agents" className="gap-1.5 font-mono text-xs">
                <Bot className="h-3.5 w-3.5" /> 智能体
              </TabsTrigger>
              <TabsTrigger value="appearance" className="gap-1.5 font-mono text-xs">
                <Palette className="h-3.5 w-3.5" /> 外观
              </TabsTrigger>
            </TabsList>
          </div>

          <div className="max-h-[calc(100vh-13rem)] overflow-y-auto px-5 py-4">
            <TabsContent value="models" className="mt-0">
              <ModelsPanel compact />
            </TabsContent>
            <TabsContent value="skills" className="mt-0">
              <SkillsPanel />
            </TabsContent>
            <TabsContent value="agents" className="mt-0">
              <AgentsPanel />
            </TabsContent>
            <TabsContent value="appearance" className="mt-0 space-y-4">
              <div>
                <p className="label-tag mb-2">theme · 主题</p>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <ThemeCard
                    active={theme === "dark"}
                    onClick={() => pick("dark")}
                    icon={<Moon className="h-4 w-4" />}
                    title="深色 · ink-terminal"
                    desc="默认。低亮背景 + 琥珀色设计轨，长时间跑流程更省眼。"
                    swatch="bg-[oklch(0.145_0.014_255)]"
                  />
                  <ThemeCard
                    active={theme === "light"}
                    onClick={() => pick("light")}
                    icon={<Sun className="h-4 w-4" />}
                    title="浅色 · paper"
                    desc="白天看论文与截图对照更清楚；对比度仍满足可读性。"
                    swatch="bg-[oklch(0.975_0.004_95)]"
                  />
                </div>
              </div>
              <div className="hairline bg-background p-3">
                <p className="label-tag mb-1.5">说明</p>
                <p className="text-xs leading-relaxed text-muted-foreground">
                  主题只影响界面配色，不影响生成的网页产物与论文排版；产物样式由选题方向里的 skill 规则决定。
                </p>
              </div>
            </TabsContent>
          </div>
        </Tabs>
      </div>
    </div>,
    document.body,
  );
}

function ThemeCard({
  active, onClick, icon, title, desc, swatch,
}: {
  active: boolean;
  onClick: () => void;
  icon: React.ReactNode;
  title: string;
  desc: string;
  swatch: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "hairline flex items-start gap-3 p-3 text-left transition-colors",
        active ? "border-track-design bg-track-design/10" : "bg-background hover:border-muted-foreground/40"
      )}
    >
      <span className={cn("mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center border border-border", swatch)}>
        <span className="text-foreground">{icon}</span>
      </span>
      <span className="min-w-0">
        <span className="flex items-center gap-2">
          <span className="font-mono text-sm font-bold text-foreground">{title}</span>
          {active && <span className="font-mono text-[0.6rem] text-track-design">当前</span>}
        </span>
        <span className="mt-1 block text-xs leading-relaxed text-muted-foreground">{desc}</span>
      </span>
    </button>
  );
}
