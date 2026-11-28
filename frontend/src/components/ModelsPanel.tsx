import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import {
  Cpu, KeyRound, PlugZap, RefreshCw, CheckCircle2, XCircle, Loader2,
  ChevronDown, ListChecks, Wand2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import {
  Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { useRun } from "@/lib/store";
import {
  activateModel, listModels, probeModel, remoteModels, saveModel, testModel,
  type ModelProfile, type ModelTestResult, type ModelsSnapshot, type ProbeResult,
} from "@/lib/api";
import { cn } from "@/lib/utils";

/** 常见 OpenAI 兼容端点预设：点一下就把 base_url + 推荐模型填好。 */
const PRESETS = [
  { id: "deepseek", label: "DeepSeek", base_url: "https://api.deepseek.com/", model: "deepseek-chat", note: "国内直连，便宜" },
  { id: "openai", label: "OpenAI", base_url: "https://api.openai.com/v1", model: "gpt-4o-mini", note: "官方端点" },
  { id: "kimi", label: "Kimi / Moonshot", base_url: "https://api.moonshot.cn/v1", model: "moonshot-v1-8k", note: "长上下文" },
  { id: "qwen", label: "通义千问", base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1", model: "qwen-plus", note: "阿里云" },
  { id: "zhipu", label: "智谱 GLM", base_url: "https://open.bigmodel.cn/api/paas/v4", model: "glm-4-plus", note: "glm 系列" },
  { id: "groq", label: "Groq", base_url: "https://api.groq.com/openai/v1", model: "llama-3.1-8b-instant", note: "免费额度快" },
  { id: "ollama", label: "Ollama 本地", base_url: "http://localhost:11434/v1", model: "qwen2.5:7b", note: "无需 key" },
  { id: "custom", label: "自定义", base_url: "", model: "", note: "任意兼容端点" },
] as const;

export function ModelsPanel({ compact = false }: { compact?: boolean }) {
  const { config, setConfig } = useRun();
  const [snap, setSnap] = useState<ModelsSnapshot | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<ModelProfile | null>(null);
  const [saving, setSaving] = useState(false);
  const [testState, setTestState] = useState<Record<string, { testing?: boolean; result?: ModelTestResult }>>({});
  const [showAll, setShowAll] = useState(false);

  // 快捷接入表单（默认落在 openai_any 档）
  const [preset, setPreset] = useState<string>("deepseek");
  const [keyInput, setKeyInput] = useState("");
  const [baseUrl, setBaseUrl] = useState<string>(PRESETS[0].base_url);
  const [model, setModel] = useState<string>(PRESETS[0].model);
  const [modelsList, setModelsList] = useState<string[]>([]);
  const [probing, setProbing] = useState(false);
  const [probe, setProbe] = useState<ProbeResult | null>(null);
  const [fetchingModels, setFetchingModels] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setSnap(await listModels());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  const active = snap?.default_profile ?? "";
  const activeProfile = useMemo(
    () => snap?.profiles.find((p) => p.name === active),
    [snap, active]
  );
  const activeTest = testState[active]?.result;

  const applyPreset = (id: string) => {
    const p = PRESETS.find((x) => x.id === id) ?? PRESETS[0];
    setPreset(id);
    setBaseUrl(p.base_url);
    setModel(p.model);
    setProbe(null);
    setModelsList([]);
  };

  const fetchModels = async () => {
    setFetchingModels(true);
    setProbe(null);
    try {
      const r = await remoteModels({ name: active, base_url: baseUrl, api_key: keyInput.trim() });
      if (!r.ok) {
        toast.error(r.error || "获取模型列表失败");
        return;
      }
      setModelsList(r.models);
      if (r.models.length === 0) {
        toast.error("端点返回空列表，可手动填模型名");
        return;
      }
      toast.success(`拿到 ${r.models.length} 个模型，可从下拉里选`);
      if (!r.models.includes(model)) setModel(r.models[0]);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    } finally {
      setFetchingModels(false);
    }
  };

  const doProbe = async () => {
    if (!baseUrl.trim() || !model.trim()) {
      toast.error("端点与模型名都要填");
      return;
    }
    setProbing(true);
    setProbe(null);
    try {
      const r = await probeModel({ name: active, base_url: baseUrl.trim(), api_key: keyInput.trim(), model: model.trim() });
      setProbe(r);
      if (r.ok) toast.success(`连通正常 · ${r.latency_ms ?? "?"}ms`);
      else toast.error(r.error || "连接失败");
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setProbe({ ok: false, error: msg });
      toast.error(msg);
    } finally {
      setProbing(false);
    }
  };

  const saveAndActivate = async () => {
    if (!model.trim()) { toast.error("模型名不能为空"); return; }
    setSaving(true);
    try {
      // 没测过就先测：避免把 400/401 的配置写进 .env（这是最常踩的坑）
      if (!probe?.ok) {
        const r = await probeModel({ name: active, base_url: baseUrl.trim(), api_key: keyInput.trim(), model: model.trim() });
        setProbe(r);
        if (!r.ok) {
          toast.error(`先测通再保存：${r.error || "连接失败"}`);
          return;
        }
      }
      await saveModel({
        name: "openai_any",
        base_url: baseUrl.trim(),
        api_key: keyInput.trim() === "" ? undefined : keyInput.trim(),
        model: model.trim(),
      });
      const act = await activateModel("openai_any");
      setSnap({ profiles: act.profiles, default_profile: act.default_profile });
      setConfig({ tier: "openai_any" as typeof config.tier });
      setKeyInput("");
      toast.success("已保存并启用，跑 live 就会用这个模型");
      void refresh();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const doTest = async (p: ModelProfile) => {
    setTestState((s) => ({ ...s, [p.name]: { testing: true } }));
    try {
      const r = await testModel(p.name);
      setTestState((s) => ({ ...s, [p.name]: { result: r } }));
      if (r.ok) toast.success(`${p.label} 连通正常 · ${r.latency_ms ?? "?"}ms`);
      else toast.error(r.error || "连通失败");
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setTestState((s) => ({ ...s, [p.name]: { result: { ok: false, error: msg } } }));
      toast.error(msg);
    } finally {
      setTestState((s) => ({ ...s, [p.name]: { ...s[p.name], testing: false } }));
    }
  };

  const doActivate = async (p: ModelProfile) => {
    try {
      const r = await activateModel(p.name);
      setSnap({ profiles: r.profiles, default_profile: r.default_profile });
      setConfig({ tier: (p.name === "mock" ? "mock" : p.name) as typeof config.tier });
      toast.success(`已设为默认：${p.label}`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    }
  };

  const submitEdit = async () => {
    if (!editing) return;
    setSaving(true);
    try {
      const r = await saveModel({
        name: editing.name,
        base_url: editing.base_url,
        api_key: editing.api_key === "" ? undefined : editing.api_key,
        model: editing.model,
      });
      setSnap({ profiles: r.profiles, default_profile: r.default_profile });
      toast.success("已保存到本地 .env");
      setEditing(null);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      {!compact && (
        <header className="reveal hairline bg-card p-4 sm:p-5">
          <p className="label-tag mb-1.5">llm access · 模型接入</p>
          <h1 className="font-display text-xl font-bold tracking-tight text-foreground sm:text-2xl">模型配置</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            参照 Cherry Studio 的接法：选服务商 → 填 key → 拉模型列表 → 测通 → 保存并启用。密钥只写本地
            <code className="mx-1 font-mono text-xs">.env</code>，界面只显示后 4 位。
          </p>
        </header>
      )}

      {/* 当前生效状态 */}
      <div className={cn(
        "hairline flex flex-wrap items-center gap-x-4 gap-y-2 bg-card p-3.5",
        active !== "mock" && "border-track-design/60"
      )}>
        <span className="flex h-8 w-8 items-center justify-center border border-track-design font-mono text-sm text-track-design">
          {activeProfile?.is_mock ? "M" : <Cpu className="h-4 w-4" />}
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-mono text-xs text-muted-foreground">
            当前生效 · <span className="text-track-design">{active || "mock"}</span>
          </p>
          <p className="truncate font-mono text-sm text-foreground">
            {activeProfile?.model || "离线 Mock（无需密钥）"}
            <span className="ml-2 text-xs text-muted-foreground">{activeProfile?.base_url}</span>
          </p>
        </div>
        {activeProfile && (
          <Button variant="outline" size="sm" className="font-mono"
            onClick={() => void doTest(activeProfile)} disabled={testState[activeProfile.name]?.testing}>
            {testState[activeProfile.name]?.testing
              ? <Loader2 className="h-3.5 w-3.5 animate-spin" />
              : <PlugZap className="h-3.5 w-3.5" />} 测当前
          </Button>
        )}
        {activeTest && (
          <span className={cn("font-mono text-xs", activeTest.ok ? "text-success" : "text-destructive")}>
            {activeTest.ok ? `${activeTest.latency_ms ?? "?"}ms` : activeTest.error}
          </span>
        )}
      </div>

      {/* 快捷接入 */}
      <section className="hairline bg-card">
        <div className="flex flex-wrap items-center gap-2 border-b border-border px-3.5 py-2.5">
          <Wand2 className="h-4 w-4 text-track-design" />
          <p className="font-mono text-sm font-bold text-foreground">快捷接入</p>
          <span className="label-tag">选服务商 → 填 key → 测通 → 保存启用</span>
        </div>

        <div className="space-y-3.5 p-3.5">
          <div>
            <Label className="mb-1.5 block text-xs text-muted-foreground">服务商</Label>
            <div className="flex flex-wrap gap-1.5">
              {PRESETS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => applyPreset(p.id)}
                  title={p.note}
                  className={cn(
                    "border px-2.5 py-1.5 text-left transition-colors",
                    preset === p.id
                      ? "border-track-design bg-track-design/10 text-track-design"
                      : "border-border text-muted-foreground hover:border-muted-foreground/50 hover:text-foreground"
                  )}
                >
                  <span className="block font-mono text-xs font-bold">{p.label}</span>
                  <span className="block font-mono text-[0.6rem] opacity-70">{p.note}</span>
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="qs-key" className="text-xs text-muted-foreground">
                API Key {preset === "ollama" && <span>（本地可留空）</span>}
              </Label>
              <Input
                id="qs-key"
                type="password"
                className="font-mono"
                value={keyInput}
                autoComplete="off"
                spellCheck={false}
                onChange={(e) => { setKeyInput(e.target.value.trim()); setProbe(null); }}
                placeholder={activeProfile?.key_configured
                  ? `已配置 ${activeProfile.key_masked}，留空保持不变`
                  : "sk-...（粘贴后自动去空格）"}
              />
            </div>
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="qs-model" className="text-xs text-muted-foreground">模型名</Label>
                <button
                  type="button"
                  onClick={() => void fetchModels()}
                  disabled={fetchingModels}
                  className="inline-flex items-center gap-1 font-mono text-[0.65rem] text-track-design hover:underline disabled:opacity-50"
                >
                  {fetchingModels ? <Loader2 className="h-3 w-3 animate-spin" /> : <ListChecks className="h-3 w-3" />}
                  获取模型列表
                </button>
              </div>
              <Input
                id="qs-model"
                className="font-mono"
                value={model}
                list="gs-model-options"
                onChange={(e) => { setModel(e.target.value.trim()); setProbe(null); }}
                placeholder="deepseek-chat"
              />
              <datalist id="gs-model-options">
                {modelsList.map((m) => <option key={m} value={m} />)}
              </datalist>
              {modelsList.length > 0 && (
                <p className="font-mono text-[0.6rem] text-muted-foreground">
                  已拉取 {modelsList.length} 个，可从输入框下拉选择
                </p>
              )}
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="qs-base" className="text-xs text-muted-foreground">Base URL</Label>
            <Input
              id="qs-base"
              className="font-mono"
              value={baseUrl}
              onChange={(e) => { setBaseUrl(e.target.value.trim()); setProbe(null); }}
              placeholder="https://api.deepseek.com/"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2 border-t border-border pt-3">
            <Button variant="outline" size="sm" className="font-mono" onClick={() => void doProbe()} disabled={probing}>
              {probing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <PlugZap className="h-3.5 w-3.5" />} 测试连接
            </Button>
            <Button size="sm" className="font-mono" onClick={() => void saveAndActivate()} disabled={saving}>
              {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />} 保存并启用
            </Button>
            <span className="font-mono text-[0.65rem] text-muted-foreground">
              保存会写入 .env 的 OPENAI_* 并激活 openai_any
            </span>
          </div>

          {probe && (
            <div className={cn("flex items-start gap-1.5 font-mono text-xs", probe.ok ? "text-success" : "text-destructive")}>
              {probe.ok
                ? <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                : <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />}
              <span className="break-all">
                {probe.ok
                  ? `连通正常 · ${probe.latency_ms ?? "?"}ms · 返回「${probe.reply ?? "OK"}」`
                  : probe.error || "失败"}
              </span>
            </div>
          )}
        </div>
      </section>

      {/* 已有档位 */}
      <section className="hairline bg-card">
        <button
          type="button"
          onClick={() => setShowAll((v) => !v)}
          className="flex w-full items-center gap-2 px-3.5 py-2.5 text-left"
        >
          <ChevronDown className={cn("h-4 w-4 text-muted-foreground transition-transform", showAll && "rotate-180")} />
          <span className="font-mono text-sm font-bold text-foreground">已有档位</span>
          <span className="label-tag">mock / 免费层 / 本地</span>
          <span className="ml-auto font-mono text-[0.65rem] text-muted-foreground">
            {snap?.profiles.length ?? 0} 个
          </span>
        </button>
        {showAll && (
          <div className="space-y-1.5 border-t border-border p-3">
            {(snap?.profiles ?? []).map((p) => {
              const ts = testState[p.name];
              return (
                <div key={p.name} className={cn(
                  "flex flex-wrap items-center gap-x-3 gap-y-1.5 border border-border/70 px-3 py-2",
                  p.name === active && "border-track-design/60 bg-track-design/5"
                )}>
                  <span className="font-mono text-xs font-bold text-foreground">{p.name}</span>
                  <span className="font-mono text-[0.65rem] text-muted-foreground">{p.label}</span>
                  <span className="truncate font-mono text-[0.65rem] text-muted-foreground">{p.model || "—"}</span>
                  {p.name === active
                    ? <Badge variant="outline" className="border-success font-mono text-[0.6rem] text-success">激活</Badge>
                    : <Badge variant="outline" className="font-mono text-[0.6rem] text-muted-foreground">待用</Badge>}
                  <div className="ml-auto flex items-center gap-1">
                    {!p.is_mock && (
                      <Button variant="ghost" size="sm" className="h-7 px-2 font-mono text-[0.65rem]"
                        onClick={() => setEditing({ ...p })}>
                        <KeyRound className="h-3 w-3" /> 编辑
                      </Button>
                    )}
                    <Button variant="ghost" size="sm" className="h-7 px-2 font-mono text-[0.65rem]"
                      onClick={() => void doTest(p)} disabled={ts?.testing}>
                      {ts?.testing ? <Loader2 className="h-3 w-3 animate-spin" /> : <PlugZap className="h-3 w-3" />} 测试
                    </Button>
                    {p.name !== active && (
                      <Button variant="ghost" size="sm" className="h-7 px-2 font-mono text-[0.65rem]"
                        onClick={() => void doActivate(p)}>设为默认</Button>
                    )}
                  </div>
                  {ts?.result && (
                    <span className={cn("w-full font-mono text-[0.65rem]", ts.result.ok ? "text-success" : "text-destructive")}>
                      {ts.result.ok ? `连通正常 · ${ts.result.latency_ms ?? "?"}ms` : ts.result.error}
                    </span>
                  )}
                </div>
              );
            })}
            {(loading || error) && (
              <p className="font-mono text-[0.65rem] text-muted-foreground">{loading ? "读取中…" : error}</p>
            )}
            <div className="flex justify-end">
              <Button variant="outline" size="sm" className="font-mono" onClick={() => void refresh()} disabled={loading}>
                <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} /> 刷新
              </Button>
            </div>
          </div>
        )}
      </section>

      <Dialog open={!!editing} onOpenChange={(o) => { if (!o) setEditing(null); }}>
        <DialogContent className="border-border bg-card sm:max-w-lg">
          <DialogHeader>
            <DialogTitle className="font-mono text-track-design">编辑 {editing?.name}</DialogTitle>
            <DialogDescription>修改后写入本地 .env（复用 models.yaml 声明的环境变量名）</DialogDescription>
          </DialogHeader>
          {editing && (
            <div className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="m-base" className="text-xs text-muted-foreground">Base URL</Label>
                <Input id="m-base" className="font-mono" value={editing.base_url}
                  onChange={(e) => setEditing({ ...editing, base_url: e.target.value })}
                  placeholder="https://api.deepseek.com/" />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="m-model" className="text-xs text-muted-foreground">模型名</Label>
                <Input id="m-model" className="font-mono" value={editing.model}
                  onChange={(e) => setEditing({ ...editing, model: e.target.value })}
                  placeholder={editing.model_default || "deepseek-chat"} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="m-key" className="text-xs text-muted-foreground">API Key</Label>
                <Input id="m-key" type="password" className="font-mono"
                  value={editing.api_key}
                  onChange={(e) => setEditing({ ...editing, api_key: e.target.value })}
                  placeholder={editing.key_configured ? "已配置（留空保持不变）" : "sk-..."} />
                {editing.key_configured && (
                  <p className="text-xs text-muted-foreground">输入 <code className="font-mono">__CLEAR__</code> 可清空已保存的密钥。</p>
                )}
              </div>
              <div className="flex justify-end gap-2 pt-1">
                <Button variant="outline" onClick={() => setEditing(null)}>取消</Button>
                <Button onClick={() => void submitEdit()} disabled={saving}>{saving ? "保存中…" : "保存"}</Button>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

