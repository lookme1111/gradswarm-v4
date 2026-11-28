import type { AgentId, ConfigState, GateId, Metric, ProjectJson, Track } from "@/types";
import { CODE_ARTIFACT, buildChapters, buildCitations, buildClaims, buildDefense, buildReview } from "./content";

export function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export const AGENT_META: Record<AgentId, { name: string; track: Track; cmd: string; desc: string }> = {
  orchestrator: { name: "编排器", track: "core", cmd: "all", desc: "独占 meta，调度闸门与返工" },
  scope: { name: "scope", track: "design", cmd: "plan", desc: "收敛题目，划清 in/out of scope" },
  survey: { name: "survey", track: "design", cmd: "plan", desc: "技术路线调研与方案对比" },
  architect: { name: "architect", track: "design", cmd: "plan", desc: "模块划分、接口契约、选型" },
  builder: { name: "builder", track: "design", cmd: "build", desc: "生成可运行工程代码" },
  runner: { name: "runner", track: "design", cmd: "run", desc: "子进程真执行，回填指标" },
  writer: { name: "writer", track: "thesis", cmd: "write", desc: "按模板成章，事实写 claim 标记" },
  reviewer: { name: "reviewer", track: "thesis", cmd: "review", desc: "导师+答辩组挑刺，分级" },
  defender: { name: "defender", track: "thesis", cmd: "defend", desc: "答辩问题与建议答法" },
};

export const GATE_META: { id: GateId; label: string; after: AgentId }[] = [
  { id: "g1", label: "scope 字段齐全", after: "scope" },
  { id: "g2", label: "survey ≥2 方案", after: "survey" },
  { id: "g3", label: "architect 接口非空", after: "architect" },
  { id: "g4", label: "代码可编译", after: "builder" },
  { id: "g5", label: "指标有真值", after: "runner" },
  { id: "g6", label: "章节含要点", after: "writer" },
  { id: "g7", label: "review 无 blocker", after: "reviewer" },
  { id: "g8", label: "答辩题 ≥10", after: "defender" },
];

export const PIPELINE: { agent: AgentId; gate?: GateId; durationMs: number }[] = [
  { agent: "orchestrator", durationMs: 200 },
  { agent: "scope", gate: "g1", durationMs: 350 },
  { agent: "survey", gate: "g2", durationMs: 400 },
  { agent: "architect", gate: "g3", durationMs: 400 },
  { agent: "builder", gate: "g4", durationMs: 500 },
  { agent: "runner", gate: "g5", durationMs: 600 },
  { agent: "writer", gate: "g6", durationMs: 500 },
  { agent: "reviewer", gate: "g7", durationMs: 400 },
  { agent: "defender", gate: "g8", durationMs: 350 },
];

const r2 = (n: number) => Math.round(n * 100) / 100;
const r3 = (n: number) => Math.round(n * 1000) / 1000;

export function generateProject(cfg: ConfigState): ProjectJson {
  const rnd = mulberry32(cfg.seed);
  const failed = cfg.injectFailure;
  const now = new Date().toISOString();
  const runId = `RUN-${(cfg.seed >>> 0).toString(16).toUpperCase().padStart(4, "0")}`;

  const samples = 1000 + Math.floor(rnd() * 600);
  const features = 6 + Math.floor(rnd() * 5);
  const modules = 4 + Math.floor(rnd() * 3);
  const interfaces = modules + 2 + Math.floor(rnd() * 3);
  const run1Ms = 1400 + Math.floor(rnd() * 900);
  const run2Ms = 1900 + Math.floor(rnd() * 1200);
  const baselineRmse = r2(6 + rnd() * 3);
  const rmse = r2(baselineRmse * (0.45 + rnd() * 0.15));
  const mae = r2(rmse * 0.68);
  const r2v = r3(0.86 + rnd() * 0.1);
  const latency = r2(8 + rnd() * 10);
  const throughput = Math.floor(600 + rnd() * 500);
  const coverage = r2(0.9 + rnd() * 0.08);

  const mk = (id: string, name: string, value: number | null, unit: string, src: string): Metric => ({
    id, name, value: failed && src === "RUN2" ? null : value, unit,
    source_run: src, status: failed && src === "RUN2" ? "todo" : "ok",
  });
  const metrics: Metric[] = [
    mk("m_samples", "样本规模", samples, "条", "RUN1"),
    mk("m_features", "特征维度", features, "维", "RUN1"),
    mk("m_split", "训练集占比", 0.8, "", "RUN1"),
    mk("m_modules", "模块数量", modules, "个", "RUN1"),
    mk("m_interfaces", "接口数量", interfaces, "条", "RUN1"),
    mk("m_run1_ms", "RUN1 耗时", run1Ms, "ms", "RUN1"),
    mk("m_run2_ms", "RUN2 耗时", run2Ms, "ms", "RUN2"),
    mk("m_baseline_rmse", "基线 RMSE", baselineRmse, "kWh", "RUN2"),
    mk("m_rmse", "模型 RMSE", rmse, "kWh", "RUN2"),
    mk("m_mae", "模型 MAE", mae, "kWh", "RUN2"),
    mk("m_r2", "拟合优度 R²", r2v, "", "RUN2"),
    mk("m_latency", "单次推理耗时", latency, "ms", "RUN2"),
    mk("m_throughput", "批处理吞吐", throughput, "samples/s", "RUN2"),
    mk("m_coverage", "特征覆盖率", coverage, "", "RUN2"),
  ];
  const m: Record<string, Metric> = Object.fromEntries(metrics.map((x) => [x.id, x]));

  const run1 = {
    id: "RUN1", cmd: `python artifacts/code/pipeline.py --seed ${cfg.seed} --stage build`,
    exit_code: 0, duration_ms: run1Ms, log_path: "logs/RUN1.log", status: "passed" as const,
    stdout: [
      `[gradswarm] synth seed=${cfg.seed}`,
      `{"samples": ${samples}, "features": ${features}, "train": ${Math.floor(samples * 0.8)}}`,
      `[gradswarm] modules=${modules} interfaces=${interfaces}`,
      "[gradswarm] build stage OK",
    ],
  };
  const run2 = failed
    ? {
        id: "RUN2", cmd: `python artifacts/code/pipeline.py --seed ${cfg.seed} --stage eval`,
        exit_code: 1, duration_ms: run2Ms, log_path: "logs/RUN2.log", status: "failed" as const,
        stdout: [
          `[gradswarm] eval seed=${cfg.seed}`,
          "Traceback (most recent call last):",
          '  File "pipeline.py", line 58, in main',
          "RuntimeError: injected failure (demo)",
          "[gradswarm] metrics -> None, marked TODO-待填",
        ],
      }
    : {
        id: "RUN2", cmd: `python artifacts/code/pipeline.py --seed ${cfg.seed} --stage eval`,
        exit_code: 0, duration_ms: run2Ms, log_path: "logs/RUN2.log", status: "passed" as const,
        stdout: [
          `[gradswarm] eval seed=${cfg.seed}`,
          `{"rmse": ${rmse}, "mae": ${mae}, "baseline_rmse": ${baselineRmse}}`,
          `{"r2": ${r2v}, "latency_ms": ${latency}, "throughput": ${throughput}, "coverage": ${coverage}}`,
          "[gradswarm] eval stage OK, metrics backfilled",
        ],
      };

  const experiments = [
    { id: "exp_baseline", name: "基线对比（均值 vs 回归）", status: failed ? "failed" as const : "passed" as const,
      conclusion: failed ? "执行失败，待补跑（TODO-待填）" : `回归 RMSE ${rmse} kWh 较基线 ${baselineRmse} kWh 下降 ${(((baselineRmse - rmse) / baselineRmse) * 100).toFixed(1)}%。` },
    { id: "exp_ablation", name: "特征消融", status: failed ? "failed" as const : "passed" as const,
      conclusion: failed ? "执行失败，待补跑（TODO-待填）" : `核心特征子集维持主要精度，有效覆盖率 ${coverage}，误差以随机扰动为主。` },
  ];

  const claims = buildClaims(m, failed);
  const chapters = failed ? [] : buildChapters(cfg.topic, claims);
  const review = buildReview(failed);
  const defense = failed ? [] : buildDefense();
  const citations = buildCitations();

  const executed: AgentId[] = failed
    ? ["orchestrator", "scope", "survey", "architect", "builder", "runner"]
    : ["orchestrator", "scope", "survey", "architect", "builder", "runner", "writer", "reviewer", "defender"];
  const steps = PIPELINE.map((s) => {
    const done = executed.includes(s.agent);
    const isFail = failed && s.agent === "runner";
    return {
      name: s.agent,
      status: isFail ? "failed" as const : done ? "passed" as const : "pending" as const,
      rework_rounds: isFail ? 2 : 0,
      started_at: done ? now : "", finished_at: done ? now : "",
    };
  });
  const gates = GATE_META.map((g) => {
    const idx = PIPELINE.findIndex((p) => p.gate === g.id);
    const agent = PIPELINE[idx]?.agent;
    const done = agent && executed.includes(agent);
    const isFail = failed && g.id === "g5";
    return { id: g.id, label: g.label, status: isFail ? "failed" as const : done ? "passed" as const : "pending" as const };
  });

  const t = cfg.topic;
  return {
    meta: { run_id: runId, created_at: now, updated_at: now, mode: cfg.tier, seed: cfg.seed, profile: "web-demo", steps, gates },
    config: cfg,
    design: {
      scope: {
        title: t.title, major: t.major, keywords: t.keywords, background: t.background,
        problem: t.problem, goals: t.goals, constraints: t.constraints,
        in_scope: ["通用数据流水线参考实现", "指标真跑回填与溯源", "前三章论文与答辩准备"],
        out_of_scope: ["领域专用工程（RTL/原理图/结构件）", "第4/5章与整本交稿", "live 模型实测"],
        risks: [
          { risk: "mock 产物非领域专用", mitigation: "标注演示边界，贴合题目需走 live" },
          { risk: "引用未联网核验", mitigation: "exists=null 待核验，不伪装已发表" },
        ],
      },
      survey: {
        options: [
          { name: "轻量回归流水线（标准库）", pros: ["零依赖零成本", "字节级可复现"], cons: ["表达能力有限"], relevance: "高 · 链路验证首选" },
          { name: "scikit-learn 集成模型", pros: ["精度更高", "生态成熟"], cons: ["依赖体积大"], relevance: "中 · live 可选" },
          { name: "深度时序网络", pros: ["捕捉非线性"], cons: ["算力成本高", "复现难"], relevance: "低 · 超出约束" },
        ],
        gaps: ["缺少多 seed 置信区间", "缺少真实采集数据对照"],
        recommendation: "mock 档采用轻量回归流水线验证链路；live 档按题目升级。",
      },
      architecture: {
        modules: [
          { name: "数据接入", responsibility: "种子化合成与切分", tech: "random / argparse" },
          { name: "特征工程", responsibility: "特征构造与覆盖率统计", tech: "纯 Python" },
          { name: "模型训练", responsibility: "正规方程最小二乘", tech: "纯 Python" },
          { name: "评估导出", responsibility: "误差指标与日志回填", tech: "json / math" },
        ].slice(0, modules),
        tech_stack: [{ name: "Python 标准库", cost: "0 元" }, { name: "matplotlib（图表）", cost: "0 元" }],
        milestones: [
          { name: "M1 链路跑通", acceptance: "RUN1/RUN2 exit 0" },
          { name: "M2 指标回填", acceptance: "metrics 全部有真值" },
          { name: "M3 论文三章", acceptance: "23 claim 全解析" },
        ],
      },
      interfaces: Array.from({ length: interfaces }, (_, i) => ({
        name: `iface_${i + 1}`,
        signature: `def stage_${i + 1}(ctx: dict) -> dict`,
        description: `冻结接口 ${i + 1}：设计轨写入，论文轨只读`,
      })),
      artifacts: [
        { path: "artifacts/code/pipeline.py", kind: "code", content: CODE_ARTIFACT },
        { path: "logs/RUN1.log", kind: "log", content: run1.stdout.join("\n") },
        { path: "logs/RUN2.log", kind: "log", content: run2.stdout.join("\n") },
        { path: "artifacts/figures/metrics.svg", kind: "figure" },
      ],
      runs: [run1, run2],
      metrics,
      experiments,
    },
    thesis: { chapters, claims, review, defense, citations },
    data_sources: [{ name: t.data_source, kind: "synthetic", description: "种子化合成演示数据，论文对应处显式标注「演示数据」。" }],
    repro: {
      mode: cfg.tier, seed: cfg.seed, profile: "web-demo", steps,
      runs: [run1, run2].map((r) => ({ id: r.id, cmd: r.cmd, exit_code: r.exit_code })),
    },
  };
}
