import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import type { AgentId, AgentRunState, ConfigState, GateRunState, LogLine, Phase, ProjectJson, TopicConfig } from "@/types";
import { AGENT_META, GATE_META, PIPELINE, generateProject } from "./engine";
import { adaptProject } from "./adapter";
import { execCommand, getRun, getTask, listRuns, streamTaskLog, wizardGenerate } from "./api";

export const SCHOOLS = [
  { id: "demo-univ", name: "演示大学", desc: "通用模板 · 封面占位" },
  { id: "tech-inst", name: "理工学院", desc: "工程类模板 · 章节编号" },
  { id: "normal-univ", name: "师范大学", desc: "综合类模板 · 摘要双语位" },
];
export const TIERS: { id: ConfigState["tier"]; label: string; cost: string; note: string; available: boolean }[] = [
  { id: "mock", label: "mock", cost: "0 元", note: "浏览器内离线演示，不联网不读 key", available: true },
  { id: "gemini_free", label: "gemini_free", cost: "0 元·额度内", note: "live 后端调用（需先填 key）", available: true },
  { id: "groq_free", label: "groq_free", cost: "0 元·额度内", note: "live 后端调用（需先填 key）", available: true },
  { id: "ollama", label: "ollama", cost: "0 元", note: "live 后端调用（本地 Ollama）", available: true },
  { id: "openai_any", label: "openai_any", cost: "按量", note: "live 后端调用（DeepSeek/通义/vLLM）", available: true },
];
export const PRESETS: TopicConfig[] = [
  {
    title: "基于机器学习的校园建筑能耗预测与节能评估系统",
    major: "计算机科学与技术",
    keywords: ["能耗预测", "回归分析", "特征工程", "节能评估"],
    background: "校园建筑能耗占公共机构能耗比重较高，缺乏可复现的预测与节能评估工具。",
    problem: "如何在零成本、可复现约束下，对建筑能耗进行可溯源的预测与基线对比评估。",
    goals: ["构建可运行数据流水线", "指标真跑回填并可溯源", "产出前三章论文与答辩准备"],
    constraints: ["零成本起步", "同 seed 字节级可复现", "不编造数据"],
    data_source: "种子化合成演示数据（synthetic）",
  },
  {
    title: "面向社区养老的健康指标监测与异常预警平台",
    major: "软件工程",
    keywords: ["健康监测", "异常检测", "时序数据", "预警"],
    background: "社区养老场景缺少轻量、可复现的健康指标监测与异常预警参考实现。",
    problem: "如何在演示数据上验证监测—预警链路的可溯源性与可复现性。",
    goals: ["跑通监测流水线", "异常指标真值回填", "论文数字可溯源"],
    constraints: ["零成本", "可复现", "演示数据显式标注"],
    data_source: "种子化合成演示数据（synthetic）",
  },
];

const DEFAULT_CONFIG: ConfigState = {
  topic: PRESETS[0], school: SCHOOLS[0].id, citation: "gbt7714",
  tier: "mock", seed: 42, injectFailure: false,
};

interface RunContextValue {
  phase: Phase; project: ProjectJson | null;
  agents: AgentRunState[]; gates: GateRunState[]; logs: LogLine[];
  exitCode: number | null; elapsedMs: number; config: ConfigState;
  setConfig: (patch: Partial<ConfigState>) => void;
  setTopic: (patch: Partial<TopicConfig>) => void;
  startRun: () => void; stopRun: () => void; resetRun: () => void;
  liveRunId: string | null;
  setLiveRunId: (id: string | null) => void;
  runLive: (runId: string) => Promise<void>;
  wizardRun: (domainId: string, answers: Record<string, unknown>) => Promise<void>;
}
const Ctx = createContext<RunContextValue | null>(null);
export function useRun() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useRun must be used within RunProvider");
  return v;
}

const LS_RUN = "gradswarm-run-v1";
const LS_CFG = "gradswarm-config-v1";
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const stamp = () => new Date().toLocaleTimeString("zh-CN", { hour12: false });
const initAgents = (): AgentRunState[] => (Object.keys(AGENT_META) as AgentId[]).map((id) => ({ id, status: "pending", rounds: 0 }));
const initGates = (): GateRunState[] => GATE_META.map((g) => ({ id: g.id, label: g.label, status: "pending" }));

// 把后端跑完的 project 映射回前端 agents / gates 状态
function projectToAgents(p: ProjectJson): AgentRunState[] {
  return (Object.keys(AGENT_META) as AgentId[]).map((id) => {
    if (id === "orchestrator") return { id, status: "passed", rounds: 0 };
    const step = p.meta.steps.find((s) => s.name === id);
    const status: AgentRunState["status"] =
      step?.status === "passed" ? "passed" : step?.status === "failed" ? "failed" : "pending";
    return { id, status, rounds: step?.rework_rounds ?? 0 };
  });
}
function projectToGates(p: ProjectJson): GateRunState[] {
  return p.meta.gates.map((g) => ({ id: g.id, label: g.label, status: g.status as GateRunState["status"] }));
}

export function RunProvider({ children }: { children: ReactNode }) {
  const [config, setConfigState] = useState<ConfigState>(() => {
    try { const s = localStorage.getItem(LS_CFG); if (s) return { ...DEFAULT_CONFIG, ...JSON.parse(s) }; } catch { /* ignore */ }
    return DEFAULT_CONFIG;
  });
  const [phase, setPhase] = useState<Phase>("idle");
  const [project, setProject] = useState<ProjectJson | null>(null);
  const [agents, setAgents] = useState<AgentRunState[]>(initAgents);
  const [gates, setGates] = useState<GateRunState[]>(initGates);
  const [logs, setLogs] = useState<LogLine[]>([]);
  const [exitCode, setExitCode] = useState<number | null>(null);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [autoPending, setAutoPending] = useState(false);
  const [liveRunId, setLiveRunIdState] = useState<string | null>(null);
  const abortRef = useRef(false);
  const logId = useRef(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    let storedRunId = "";
    try {
      const s = localStorage.getItem(LS_RUN);
      if (s) {
        const d = JSON.parse(s);
        if (d.project) {
          storedRunId = String(d.project.meta?.run_id ?? "");
          setProject(d.project); setPhase(d.phase); setExitCode(d.exitCode); setLogs(d.logs ?? []);
          setAgents(d.agents ?? initAgents()); setGates(d.gates ?? initGates());
        }
      }
    } catch { /* ignore */ }

    // 缓存里的 project 可能是旧版 adapter 的产物（字段映射变了会算错核验），
    // 有 run_id 就回后端重取一次，用当前 adapter 重新组装。
    const hydrate = async (runId: string, fallbackDone: boolean) => {
      const raw = await getRun(runId);
      const proj = adaptProject(raw);
      setProject(proj);
      setAgents(projectToAgents(proj));
      setGates(projectToGates(proj));
      setLiveRunIdState(runId);
      if (fallbackDone) { setPhase("done"); setExitCode(0); }
    };

    if (storedRunId) {
      void hydrate(storedRunId, false).catch(() => { /* 后端没起就先用缓存 */ });
      return;
    }

    // 没有本地缓存时，自动挂到最近一次跑完的运行：论文 / 事实源 / 核验页否则会一片空白
    void (async () => {
      try {
        const res = await listRuns();
        const list = res.runs.filter((r) => r.has_project);
        if (!list.length) return;
        const pick = [...list].sort((a, b) =>
          ((b.stage === "done" ? 1 : 0) - (a.stage === "done" ? 1 : 0)) ||
          ((b.mtime ?? 0) - (a.mtime ?? 0)))[0];
        await hydrate(pick.run_id, true);
      } catch { /* 后端没起就保持空状态 */ }
    })();
  }, []);
  useEffect(() => { try { localStorage.setItem(LS_CFG, JSON.stringify(config)); } catch { /* ignore */ } }, [config]);
  useEffect(() => {
    if (phase === "done" || phase === "blocked") {
      try { localStorage.setItem(LS_RUN, JSON.stringify({ project, phase, exitCode, logs: logs.slice(-200), agents, gates })); } catch { /* ignore */ }
    }
  }, [phase, project, exitCode, logs, agents, gates]);

  const pushLog = useCallback((level: LogLine["level"], text: string) => {
    setLogs((l) => [...l, { id: ++logId.current, time: stamp(), level, text }]);
  }, []);
  const setAgent = (id: AgentId, status: AgentRunState["status"], rounds?: number) =>
    setAgents((a) => a.map((x) => (x.id === id ? { ...x, status, rounds: rounds ?? x.rounds } : x)));
  const setGate = (id: string, status: GateRunState["status"]) =>
    setGates((g) => g.map((x) => (x.id === id ? { ...x, status } : x)));

  const setConfig = useCallback((patch: Partial<ConfigState>) => setConfigState((c) => ({ ...c, ...patch })), []);
  const setTopic = useCallback((patch: Partial<TopicConfig>) => setConfigState((c) => ({ ...c, topic: { ...c.topic, ...patch } })), []);

  const stopRun = useCallback(() => {
    abortRef.current = true;
    if (timerRef.current) clearInterval(timerRef.current);
    setPhase("idle"); setProject(null); setExitCode(null);
    setAgents(initAgents()); setGates(initGates());
    pushLog("warn", "用户中止运行，事实源未落盘。");
  }, [pushLog]);

  const resetRun = useCallback(() => {
    abortRef.current = true;
    if (timerRef.current) clearInterval(timerRef.current);
    setPhase("idle"); setProject(null); setExitCode(null); setLogs([]); setElapsedMs(0);
    setAgents(initAgents()); setGates(initGates());
    try { localStorage.removeItem(LS_RUN); } catch { /* ignore */ }
  }, []);

  const setLiveRunId = useCallback((id: string | null) => setLiveRunIdState(id), []);

  // live 模式：对已初始化的 run_id 走真实后端（subprocess + 已配置模型）
  const runLive = useCallback(async (runId: string) => {
    if (phase === "running") return;
    // 已有结果的 run 再跑会覆盖 project.json 和产物；先问一句，避免把别的方向的
    // 运行目录（比如 IC 的 ic_iverilog_test）当成新题的实验田。
    if (runId && (phase === "done" || phase === "blocked")) {
      const ok = window.confirm(
        `runs/${runId} 已有运行结果，继续会覆盖 project.json 与产物。\n` +
        `要给新题目跑，请在左侧「选题向导」新建运行。\n\n仍要覆盖本次运行吗？`,
      );
      if (!ok) return;
    }
    abortRef.current = false;
    setProject(null); setPhase("running"); setLogs([]); setExitCode(null); setElapsedMs(0);
    setAgents(initAgents()); setGates(initGates());
    const t0 = Date.now();
    timerRef.current = setInterval(() => setElapsedMs(Date.now() - t0), 100);
    const isMock = config.tier === "mock";
    const profile = config.tier;
    pushLog("cmd", `gradswarm all --run-dir ${runId} --mode ${isMock ? "mock" : "live"}${isMock ? "" : ` --profile ${profile}`}`);
    pushLog("info", isMock ? "后端 mock 执行：离线跑通设计轨 → 论文轨" : "后端 live 执行：调用已配置模型跑设计轨 → 论文轨");
    try {
      const { task_id } = await execCommand({
        command: "all",
        run_id: runId,
        mock: isMock,
        profile: isMock ? undefined : profile,
      });
      pushLog("info", `后台任务 ${task_id} 已启动，实时日志流接入…`);
      await streamTaskLog(task_id, (line) => pushLog("info", line));
      const task = await getTask(task_id);
      const code = task.returncode ?? 1;
      pushLog(code === 0 ? "ok" : "err", `任务结束 · exit ${code}`);
      try {
        const raw = await getRun(runId);
        const proj = adaptProject(raw);
        setProject(proj);
        setAgents(projectToAgents(proj));
        setGates(projectToGates(proj));
      } catch (e) {
        pushLog("warn", `读取 project.json 失败：${e instanceof Error ? e.message : String(e)}`);
      }
      if (timerRef.current) clearInterval(timerRef.current);
      if (code === 0) {
        setPhase("done"); setExitCode(0);
        pushLog("ok", `exit 0 · 全流程完成 · 事实源已落盘 runs/${runId}/project.json`);
      } else {
        setPhase("blocked"); setExitCode(code);
        pushLog("err", `exit ${code} · 存在 blocker，详见核验页。`);
      }
    } catch (e) {
      if (timerRef.current) clearInterval(timerRef.current);
      const msg = e instanceof Error ? e.message : String(e);
      pushLog("err", msg);
      setPhase("idle");
    }
  }, [config.tier, phase, pushLog]);

  // 选题向导：生成题目 + 初始化运行目录 + 立即跑全流程
  const wizardRun = useCallback(async (domainId: string, answers: Record<string, unknown>) => {
    const mode = config.tier === "mock" ? "mock" : "live";
    const gen = await wizardGenerate({ domain_id: domainId, answers, mode, seed: config.seed });
    const runId = gen.run_id;
    setLiveRunIdState(runId);
    pushLog("ok", `选题向导完成：${gen.title}（run_id=${runId}，topic=${gen.topic_id}）`);
    await runLive(runId);
  }, [config.tier, config.seed, pushLog, runLive]);

  const startRun = useCallback(async () => {
    if (phase === "running") return;
    if (config.tier !== "mock") {
      if (!liveRunId) {
        pushLog("warn", "live 模式请先在「选题向导」生成题目与运行目录，或切回 mock 离线演示。");
        return;
      }
      await runLive(liveRunId);
      return;
    }
    abortRef.current = false;
    const p = generateProject(config);
    setProject(null); setPhase("running"); setLogs([]); setExitCode(null); setElapsedMs(0);
    setAgents(initAgents()); setGates(initGates());
    const t0 = Date.now();
    timerRef.current = setInterval(() => setElapsedMs(Date.now() - t0), 100);
    pushLog("cmd", `gradswarm all --mode ${config.tier} --seed ${config.seed} --school ${config.school}`);
    pushLog("info", `单一事实源 runs/${p.meta.run_id}/project.json 初始化（原子写 tmp+replace）`);
    let blocked = false;
    for (const step of PIPELINE) {
      if (abortRef.current) break;
      const meta = AGENT_META[step.agent];
      setAgent(step.agent, "running");
      pushLog("info", `[${meta.track}] ${step.agent} 启动 · ${meta.desc}`);
      await sleep(step.durationMs);
      if (abortRef.current) break;
      const willFail = config.injectFailure && step.agent === "runner";
      if (willFail) {
        for (let r = 1; r <= 2; r++) {
          setAgent("runner", "rework", r);
          pushLog("warn", `闸门 g5 失败：指标无真值 → 自动返工 runner 第 ${r}/2 轮`);
          await sleep(650);
          if (abortRef.current) break;
        }
        setAgent("runner", "failed", 2);
        setGate("g5", "failed");
        pushLog("err", "RUN2 exit 1 · metrics value=None 标 TODO-待填 · 实验标 failed");
        pushLog("err", "返工 2 轮仍失败，编排器停机：卡在 g5（指标有真值）。论文轨不放行。");
        blocked = true;
        break;
      }
      setAgent(step.agent, "passed");
      if (step.agent === "runner") {
        pushLog("cmd", p.design.runs[1].cmd);
        p.design.runs[1].stdout.forEach((l) => pushLog("info", l));
        pushLog("ok", `RUN2 exit 0 · ${p.design.runs[1].duration_ms}ms · 指标回填 ${p.design.metrics.filter((m) => m.status === "ok").length} 项`);
      }
      if (step.agent === "writer") pushLog("ok", `论文三章生成 · claim 标记 ${p.thesis.claims.length} 条`);
      if (step.agent === "reviewer") pushLog("ok", p.thesis.review.summary);
      if (step.agent === "defender") pushLog("ok", `答辩问题 ${p.thesis.defense.length} 条（≥10 达标）`);
      if (step.gate) {
        await sleep(80);
        setGate(step.gate, "passed");
        pushLog("ok", `闸门 ${step.gate} 通过 · ${GATE_META.find((g) => g.id === step.gate)?.label}`);
      }
    }
    if (timerRef.current) clearInterval(timerRef.current);
    if (abortRef.current) { setPhase("idle"); return; }
    setProject(p);
    if (blocked) { setPhase("blocked"); setExitCode(1); pushLog("err", "exit 1 · 存在 blocker，详见核验页。"); }
    else { setPhase("done"); setExitCode(0); pushLog("ok", `exit 0 · 8/8 闸门通过 · ${p.thesis.claims.length} claim 全解析 · 事实源已落盘。`); }
  }, [config, phase, pushLog, runLive, liveRunId]);

  // 可复现深链：?autorun=1 挂载即运行；?fail=1 注入执行失败（演示 g5 拦截）
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    if (q.get("autorun") === "1") {
      if (q.get("fail") === "1") setConfigState((c) => ({ ...c, injectFailure: true }));
      setAutoPending(true);
    }
  }, []);
  useEffect(() => {
    if (autoPending && phase === "idle" && config.tier === "mock") {
      setAutoPending(false);
      startRun();
    }
  }, [autoPending, phase, config.tier, startRun]);

  return (
    <Ctx.Provider value={{ phase, project, agents, gates, logs, exitCode, elapsedMs, config, setConfig, setTopic, startRun, stopRun, resetRun, liveRunId, setLiveRunId, runLive, wizardRun }}>
      {children}
    </Ctx.Provider>
  );
}
