import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Bot, Plus, Puzzle, RefreshCw, Trash2, PencilLine, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import {
  deleteAgent, deleteSkill, listRegistry, saveAgent, saveSkill,
  type AgentItem, type RegistrySnapshot, type SkillItem,
} from "@/lib/api";
import { cn } from "@/lib/utils";

const DOMAIN_LABEL: Record<string, string> = {
  any: "通用", web: "网页方向", ic: "集成电路方向", other: "其他方向",
};

/** 两个面板共用的取数逻辑：一次请求同时拿到 skills + agents。 */
function useRegistry() {
  const [snap, setSnap] = useState<RegistrySnapshot | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setSnap(await listRegistry());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);
  return { snap, setSnap, loading, error, refresh };
}

function Row({
  icon, title, subtitle, enabled, builtin, onToggle, onEdit, onDelete, children,
}: {
  icon: React.ReactNode;
  title: string;
  subtitle: string;
  enabled: boolean;
  builtin?: boolean;
  onToggle: (v: boolean) => void;
  onEdit: () => void;
  onDelete: () => void;
  children?: React.ReactNode;
}) {
  const [confirming, setConfirming] = useState(false);
  return (
    <div className={cn("hairline bg-card p-3.5 transition-colors", enabled ? "border-track-design/60" : "opacity-80")}>
      <div className="flex items-start gap-3">
        <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center border border-border text-track-design">
          {icon}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="truncate font-mono text-sm font-bold text-foreground">{title}</p>
            {builtin && <Badge variant="outline" className="font-mono text-[0.6rem] text-muted-foreground">内置</Badge>}
            <span className="font-mono text-[0.65rem] text-muted-foreground">{enabled ? "已启用" : "未启用"}</span>
          </div>
          <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{subtitle || "—"}</p>
          {children}
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <Switch checked={enabled} onCheckedChange={onToggle} aria-label="启用开关" />
          <Button variant="ghost" size="sm" className="h-7 w-7 p-0" onClick={onEdit} aria-label="编辑">
            <PencilLine className="h-3.5 w-3.5" />
          </Button>
          <Button
            variant="ghost" size="sm"
            className={cn("h-7 p-0 text-xs", confirming ? "w-14 text-destructive" : "w-7 text-muted-foreground")}
            disabled={builtin}
            title={builtin ? "内置条目不可删除，可关闭启用" : "删除"}
            onClick={() => {
              if (!confirming) { setConfirming(true); setTimeout(() => setConfirming(false), 3000); return; }
              onDelete();
            }}
          >
            {confirming ? "确认" : <Trash2 className="h-3.5 w-3.5" />}
          </Button>
        </div>
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------- //
// 技能
// --------------------------------------------------------------------------- //

export function SkillsPanel() {
  const { snap, setSnap, loading, error, refresh } = useRegistry();
  const [editing, setEditing] = useState<Partial<SkillItem> | null>(null);
  const [saving, setSaving] = useState(false);

  const openNew = () => setEditing({ name: "", description: "", domain: "any", rules: [], enabled: true });

  const persist = async (body: Partial<SkillItem> & { name: string }) => {
    const r = await saveSkill(body);
    setSnap({ skills: r.skills, agents: r.agents });
  };

  const toggle = async (s: SkillItem, v: boolean) => {
    try { await persist({ ...s, enabled: v }); } catch (e) { toast.error(e instanceof Error ? e.message : String(e)); }
  };

  const remove = async (s: SkillItem) => {
    try {
      const r = await deleteSkill(s.id);
      setSnap({ skills: r.skills, agents: r.agents });
      toast.success(`已删除技能 ${s.name}`);
    } catch (e) { toast.error(e instanceof Error ? e.message : String(e)); }
  };

  const submit = async () => {
    if (!editing?.name?.trim()) { toast.error("技能名称不能为空"); return; }
    setSaving(true);
    try {
      const r = await saveSkill({
        id: editing.id, name: editing.name.trim(), description: editing.description ?? "",
        domain: (editing.domain ?? "any") as SkillItem["domain"],
        rules: editing.rules ?? [], enabled: editing.enabled ?? true,
      });
      setSnap({ skills: r.skills, agents: r.agents });
      toast.success("技能已保存");
      setEditing(null);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-muted-foreground">
          启用的技能会以「约束条目」注入生成提示词；未填规则等于只启用一个占位条目。
        </p>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={refresh} disabled={loading} className="font-mono">
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} /> 刷新
          </Button>
          <Button size="sm" onClick={openNew} className="font-mono">
            <Plus className="h-3.5 w-3.5" /> 新建技能
          </Button>
        </div>
      </div>
      {error && <p className="font-mono text-xs text-destructive">{error}</p>}
      {(snap?.skills ?? []).map((s) => (
        <Row
          key={s.id}
          icon={<Puzzle className="h-4 w-4" />}
          title={s.name}
          subtitle={s.description || "未填写说明"}
          enabled={s.enabled}
          builtin={s.builtin}
          onToggle={(v) => void toggle(s, v)}
          onEdit={() => setEditing({ ...s, rules: [...s.rules] })}
          onDelete={() => void remove(s)}
        >
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <Badge variant="outline" className="font-mono text-[0.6rem]">{DOMAIN_LABEL[s.domain] ?? s.domain}</Badge>
            <Badge variant="outline" className="font-mono text-[0.6rem] text-muted-foreground">{s.id}</Badge>
            <span className="font-mono text-[0.6rem] text-muted-foreground">{s.rules.length} 条规则</span>
          </div>
          {s.rules.length > 0 && (
            <ul className="mt-2 space-y-0.5">
              {s.rules.slice(0, 3).map((r, i) => (
                <li key={i} className="truncate font-mono text-[0.65rem] text-muted-foreground">· {r}</li>
              ))}
              {s.rules.length > 3 && <li className="font-mono text-[0.65rem] text-muted-foreground">… 共 {s.rules.length} 条</li>}
            </ul>
          )}
        </Row>
      ))}

      <Dialog open={!!editing} onOpenChange={(o) => { if (!o) setEditing(null); }}>
        <DialogContent className="max-h-[85vh] overflow-y-auto border-border bg-card sm:max-w-xl">
          <DialogHeader>
            <DialogTitle className="font-mono text-track-design">{editing?.id ? "编辑技能" : "新建技能"}</DialogTitle>
            <DialogDescription>保存后立即生效，下一条生成任务就会带上这些约束。</DialogDescription>
          </DialogHeader>
          {editing && (
            <div className="space-y-3">
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">名称</Label>
                <Input value={editing.name ?? ""} onChange={(e) => setEditing({ ...editing, name: e.target.value })} placeholder="例如：网页无障碍规范" />
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">简介</Label>
                <Input value={editing.description ?? ""} onChange={(e) => setEditing({ ...editing, description: e.target.value })} placeholder="一句话说明这条约束管什么" />
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">适用方向</Label>
                <Select value={editing.domain ?? "any"} onValueChange={(v) => setEditing({ ...editing, domain: v as SkillItem["domain"] })}>
                  <SelectTrigger className="font-mono"><SelectValue /></SelectTrigger>
                  <SelectContent className="bg-popover">
                    {Object.entries(DOMAIN_LABEL).map(([k, v]) => (
                      <SelectItem key={k} value={k} className="font-mono">{v}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">规则（一行一条）</Label>
                <Textarea
                  rows={6}
                  value={(editing.rules ?? []).join("\n")}
                  onChange={(e) => setEditing({ ...editing, rules: e.target.value.split("\n") })}
                  placeholder={"必须使用语义化标签\n首屏 1.5s 内可交互\n深色模式下对比度 ≥ 4.5:1"}
                  className="font-mono text-xs"
                />
              </div>
              <div className="flex items-center justify-between border-t border-border pt-3">
                <div className="flex items-center gap-2">
                  <Switch checked={editing.enabled ?? true} onCheckedChange={(v) => setEditing({ ...editing, enabled: v })} />
                  <span className="text-xs text-muted-foreground">立即启用</span>
                </div>
                <div className="flex gap-2">
                  <Button variant="outline" onClick={() => setEditing(null)}>取消</Button>
                  <Button onClick={() => void submit()} disabled={saving}>
                    {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} 保存
                  </Button>
                </div>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

// --------------------------------------------------------------------------- //
// 智能体
// --------------------------------------------------------------------------- //

const STAGES = ["scope", "survey", "architect", "builder", "runner", "writer", "reviewer", "defender"];

export function AgentsPanel() {
  const { snap, setSnap, loading, error, refresh } = useRegistry();
  const [editing, setEditing] = useState<Partial<AgentItem> | null>(null);
  const [saving, setSaving] = useState(false);

  const persist = async (body: Partial<AgentItem> & { name: string }) => {
    const r = await saveAgent(body);
    setSnap({ skills: r.skills, agents: r.agents });
  };

  const toggle = async (a: AgentItem, v: boolean) => {
    try { await persist({ ...a, enabled: v }); } catch (e) { toast.error(e instanceof Error ? e.message : String(e)); }
  };

  const remove = async (a: AgentItem) => {
    try {
      const r = await deleteAgent(a.id);
      setSnap({ skills: r.skills, agents: r.agents });
      toast.success(`已删除智能体 ${a.name}`);
    } catch (e) { toast.error(e instanceof Error ? e.message : String(e)); }
  };

  const submit = async () => {
    if (!editing?.name?.trim()) { toast.error("智能体名称不能为空"); return; }
    setSaving(true);
    try {
      const r = await saveAgent({
        id: editing.id, name: editing.name.trim(), description: editing.description ?? "",
        track: editing.track ?? "设计轨", model_profile: editing.model_profile ?? "",
        skills: editing.skills ?? [], system_prompt: editing.system_prompt ?? "",
        enabled: editing.enabled ?? true,
      });
      setSnap({ skills: r.skills, agents: r.agents });
      toast.success("智能体已保存");
      setEditing(null);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const toggleSkill = (id: string) => {
    setEditing((cur) => {
      if (!cur) return cur;
      const list = cur.skills ?? [];
      return { ...cur, skills: list.includes(id) ? list.filter((x) => x !== id) : [...list, id] };
    });
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-muted-foreground">
          内置八个智能体对应八个阶段；关闭某一项会停用其自定义提示词，阶段本身仍会运行。
        </p>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={refresh} disabled={loading} className="font-mono">
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} /> 刷新
          </Button>
          <Button size="sm" onClick={() => setEditing({ name: "", description: "", track: "设计轨", skills: [], system_prompt: "", enabled: true })} className="font-mono">
            <Plus className="h-3.5 w-3.5" /> 新建智能体
          </Button>
        </div>
      </div>
      {error && <p className="font-mono text-xs text-destructive">{error}</p>}
      {(snap?.agents ?? []).map((a) => (
        <Row
          key={a.id}
          icon={<Bot className="h-4 w-4" />}
          title={a.name}
          subtitle={a.description || "未填写职责说明"}
          enabled={a.enabled}
          builtin={a.builtin}
          onToggle={(v) => void toggle(a, v)}
          onEdit={() => setEditing({ ...a, skills: [...a.skills] })}
          onDelete={() => void remove(a)}
        >
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <Badge variant="outline" className="font-mono text-[0.6rem]">{a.track}</Badge>
            <Badge variant="outline" className="font-mono text-[0.6rem] text-muted-foreground">{a.id}</Badge>
            <span className="font-mono text-[0.6rem] text-muted-foreground">
              {a.model_profile ? `模型档 ${a.model_profile}` : "跟随全局模型档"}
            </span>
            {a.skills.length > 0 && (
              <span className="font-mono text-[0.6rem] text-track-thesis">挂载 {a.skills.length} 个技能</span>
            )}
          </div>
          {a.system_prompt && (
            <p className="mt-2 line-clamp-2 font-mono text-[0.65rem] text-muted-foreground">{a.system_prompt}</p>
          )}
        </Row>
      ))}

      <Dialog open={!!editing} onOpenChange={(o) => { if (!o) setEditing(null); }}>
        <DialogContent className="max-h-[85vh] overflow-y-auto border-border bg-card sm:max-w-xl">
          <DialogHeader>
            <DialogTitle className="font-mono text-track-design">{editing?.id ? "编辑智能体" : "新建智能体"}</DialogTitle>
            <DialogDescription>自定义提示词会追加到该阶段系统提示末尾，优先级高于默认说明。</DialogDescription>
          </DialogHeader>
          {editing && (
            <div className="space-y-3">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label className="text-xs text-muted-foreground">名称</Label>
                  <Input value={editing.name ?? ""} onChange={(e) => setEditing({ ...editing, name: e.target.value })} placeholder="例如：接口评审员" />
                </div>
                <div className="space-y-1.5">
                  <Label className="text-xs text-muted-foreground">所属轨</Label>
                  <Select value={editing.track ?? "设计轨"} onValueChange={(v) => setEditing({ ...editing, track: v })}>
                    <SelectTrigger className="font-mono"><SelectValue /></SelectTrigger>
                    <SelectContent className="bg-popover">
                      {["设计轨", "论文轨"].map((t) => <SelectItem key={t} value={t} className="font-mono">{t}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </div>
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">职责说明</Label>
                <Input value={editing.description ?? ""} onChange={(e) => setEditing({ ...editing, description: e.target.value })} placeholder="一句话说明它负责什么" />
              </div>
              {editing.builtin && (
                <div className="space-y-1.5">
                  <Label className="text-xs text-muted-foreground">对应阶段（内置智能体的 id 与阶段同名）</Label>
                  <p className="font-mono text-xs text-muted-foreground">{STAGES.includes(editing.id ?? "") ? `stage = ${editing.id}` : "自定义智能体不绑定阶段，仅作为约束条目注入"}</p>
                </div>
              )}
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">挂载技能</Label>
                <div className="flex flex-wrap gap-1.5">
                  {(snap?.skills ?? []).map((s) => {
                    const on = (editing.skills ?? []).includes(s.id);
                    return (
                      <button
                        key={s.id}
                        type="button"
                        onClick={() => toggleSkill(s.id)}
                        className={cn(
                          "border px-2 py-1 font-mono text-[0.65rem] transition-colors",
                          on ? "border-track-design bg-track-design/10 text-track-design" : "border-border text-muted-foreground hover:text-foreground"
                        )}
                      >
                        {s.name}
                      </button>
                    );
                  })}
                </div>
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">自定义系统提示</Label>
                <Textarea
                  rows={5}
                  value={editing.system_prompt ?? ""}
                  onChange={(e) => setEditing({ ...editing, system_prompt: e.target.value })}
                  placeholder="例如：所有接口必须先给出请求/响应示例，再给字段表。"
                  className="font-mono text-xs"
                />
              </div>
              <div className="flex items-center justify-between border-t border-border pt-3">
                <div className="flex items-center gap-2">
                  <Switch checked={editing.enabled ?? true} onCheckedChange={(v) => setEditing({ ...editing, enabled: v })} />
                  <span className="text-xs text-muted-foreground">立即启用</span>
                </div>
                <div className="flex gap-2">
                  <Button variant="outline" onClick={() => setEditing(null)}>取消</Button>
                  <Button onClick={() => void submit()} disabled={saving}>
                    {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null} 保存
                  </Button>
                </div>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
