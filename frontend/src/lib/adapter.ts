// 后端 project.json → 前端 ProjectJson 的适配层。
// 后端结构（gradswarm/core/schema.py）比前端 mock 展示模型更丰富，这里做 best-effort
// 映射：字段名对齐、缺失时用合理默认，绝不编造数据。

import type {
  ArchitectureDoc, Artifact, Chapter, Citation, Claim, ConfigState, DefenseItem,
  Experiment, GateId, InterfaceDoc, Metric, ProjectJson, ReviewIssue, RunRecord,
  ScopeDoc, StepRecord, SurveyDoc, TopicConfig,
} from "@/types";

type AnyMap = Record<string, unknown>;

const STAGE_TO_GATE: Record<string, GateId> = {
  scope: "g1", survey: "g2", architect: "g3", builder: "g4",
  runner: "g5", writer: "g6", reviewer: "g7", defender: "g8",
};
const GATE_LABEL: Record<string, string> = {
  scope: "scope 字段齐全", survey: "survey ≥2 方案", architect: "architect 接口非空",
  builder: "代码可编译", runner: "指标有真值", writer: "章节含要点",
  reviewer: "review 无 blocker", defender: "答辩题 ≥10",
};

const asStr = (v: unknown, d = ""): string => (typeof v === "string" ? v : v == null ? d : String(v));
const asNum = (v: unknown, d = 0): number => (typeof v === "number" ? v : d);
const asArr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const asMap = (v: unknown): AnyMap => (v && typeof v === "object" && !Array.isArray(v) ? (v as AnyMap) : {});
const asStrArr = (v: unknown): string[] => asArr(v).map((x) => asStr(x)).filter(Boolean);

function parseBodyToSections(body: string): Chapter["sections"] {
  if (!body) return [];
  // 按 markdown 标题切分；无标题时整段作为一个 section
  const lines = body.split("\n");
  const sections: Chapter["sections"] = [];
  let cur: { heading: string; paragraphs: string[] } | null = null;
  const flush = () => {
    if (cur && cur.paragraphs.length) sections.push(cur);
    cur = null;
  };
  for (const line of lines) {
    const m = line.match(/^#{2,4}\s+(.+)$/);
    if (m) {
      flush();
      cur = { heading: m[1].trim(), paragraphs: [] };
    } else if (line.trim()) {
      if (!cur) cur = { heading: "", paragraphs: [] };
      cur.paragraphs.push(line.trim());
    } else if (cur && cur.paragraphs.length) {
      // 空行作为段落分隔
      cur.paragraphs.push("");
    }
  }
  flush();
  if (!sections.length) return [{ heading: "", paragraphs: [body.trim()] }];
  return sections;
}

function mapMetrics(raw: unknown[]): Metric[] {
  return raw.map((x) => {
    const m = asMap(x);
    const evidence = asMap(m.evidence);
    return {
      id: asStr(m.id),
      name: asStr(m.name),
      value: m.value == null ? null : asNum(m.value),
      unit: asStr(m.unit),
      source_run: asStr(evidence.ref),
      status: (m.value == null ? "todo" : "ok") as Metric["status"],
    };
  });
}

function mapRuns(raw: unknown[]): RunRecord[] {
  return raw.map((x) => {
    const r = asMap(x);
    const code = r.exit_code == null ? -1 : asNum(r.exit_code);
    return {
      id: asStr(r.id),
      cmd: asStr(r.cmd),
      exit_code: code,
      duration_ms: Math.round(asNum(r.duration_s) * 1000),
      stdout: asStr(r.stdout_tail).split("\n").filter(Boolean),
      log_path: asStr(r.log_path),
      status: (code === 0 ? "passed" : "failed") as RunRecord["status"],
    };
  });
}

function mapExperiments(raw: unknown[]): Experiment[] {
  return raw.map((x) => {
    const e = asMap(x);
    const st = asStr(e.status);
    return {
      id: asStr(e.id),
      name: asStr(e.name),
      conclusion: asStr(e.conclusion),
      status: (st === "done" ? "passed" : "failed") as Experiment["status"],
    };
  });
}

function mapArtifacts(raw: unknown[]): Artifact[] {
  return raw.map((x) => {
    const a = asMap(x);
    const kind = asStr(a.kind);
    return {
      path: asStr(a.path),
      kind: (kind === "chart" || kind === "screenshot" ? "figure" : kind === "thesis" || kind === "doc" ? "thesis" : kind === "log" ? "log" : "code") as Artifact["kind"],
    };
  });
}

function mapClaims(raw: unknown[]): Claim[] {
  const KINDS = ["metric", "run", "experiment", "requirement", "module", "interface", "artifact", "citation"];
  return raw.map((x) => {
    const c = asMap(x);
    const ev = asMap(c.evidence);
    const kind = asStr(ev.kind);
    return {
      id: asStr(c.id),
      text: asStr(c.text),
      source: {
        // 后端 evidence.kind 有 8 种，别把 requirement/module 等一律压成 metric（会假报“溯源问题”）
        type: (KINDS.includes(kind) ? kind : "metric") as Claim["source"]["type"],
        ref: asStr(ev.ref),
      },
    };
  });
}

function mapChapters(raw: unknown[], claims: Claim[]): Chapter[] {
  if (!raw.length) return [];
  return raw.map((x) => {
    const c = asMap(x);
    const id = asStr(c.no, asStr(c.id));
    const title = asStr(c.title);
    const claimIds = asStrArr(c.claims);
    const keyPoints = claimIds
      .map((cid) => claims.find((cl) => cl.id === cid)?.text)
      .filter((s): s is string => Boolean(s))
      .slice(0, 6);
    return {
      id,
      title: title || `第${id}章`,
      sections: parseBodyToSections(asStr(c.body)),
      key_points: keyPoints,
    };
  });
}

function mapCitations(raw: unknown[]): Citation[] {
  return raw.map((x) => {
    const c = asMap(x);
    const authors = asStrArr(c.authors);
    const vb = asStr(c.verified_by);
    return {
      id: asStr(c.id),
      title: asStr(c.title),
      authors: authors.join(", "),
      year: c.year == null ? 0 : asNum(c.year),
      doi: asStr(c.doi),
      exists: (c.exists == null ? null : c.exists === true) as boolean | null,
      note: vb && vb !== "none" ? `已核验: ${vb}` : "待核验",
    };
  });
}

function mapReview(raw: AnyMap): ProjectJson["thesis"]["review"] {
  const issues: ReviewIssue[] = asArr(raw.issues).map((x) => {
    const i = asMap(x);
    return {
      severity: (asStr(i.severity) as ReviewIssue["severity"]) || "minor",
      location: asStr(i.where),
      message: asStr(i.desc),
      suggestion: "",
    };
  });
  const b = issues.filter((i) => i.severity === "blocker").length;
  const m = issues.filter((i) => i.severity === "major").length;
  const n = issues.filter((i) => i.severity === "minor").length;
  return {
    issues,
    summary: issues.length ? `模拟评审：${b} blocker / ${m} major / ${n} minor。` : "无评审意见。",
  };
}

function mapDefense(raw: AnyMap): DefenseItem[] {
  return asArr(raw.questions).map((x) => {
    const q = asMap(x);
    return {
      question: asStr(q.q),
      answer: asStr(q.suggested_answer),
      evidence: asStrArr(q.evidence_refs),
    };
  });
}

function mapSteps(stagesDone: string[], gates: AnyMap): { steps: StepRecord[]; gates: ProjectJson["meta"]["gates"] } {
  const stageOrder = ["scope", "survey", "architect", "builder", "runner", "writer", "reviewer", "defender"];
  const doneSet = new Set(stagesDone);
  const steps: StepRecord[] = stageOrder.map((s) => {
    const g = asMap(gates[s]);
    const st = asStr(g.status);
    return {
      name: s,
      status: (doneSet.has(s) ? "passed" : st === "fail" ? "failed" : "pending") as StepRecord["status"],
      rework_rounds: asNum(g.rounds),
      started_at: "",
      finished_at: "",
    };
  });
  const gateRecs = stageOrder.map((s, i) => {
    const g = asMap(gates[s]);
    const st = asStr(g.status);
    return {
      id: STAGE_TO_GATE[s] as GateId,
      label: GATE_LABEL[s] ?? s,
      status: (st === "pass" ? "passed" : st === "fail" ? "failed" : "pending") as ProjectJson["meta"]["gates"][number]["status"],
    };
  });
  return { steps, gates: gateRecs };
}

function topicToScope(t: AnyMap): ScopeDoc {
  const cons = asMap(t.constraints);
  const constraints = [
    `周期 ${asNum(cons.weeks, 16)} 周`,
    `预算 ${asNum(cons.budget_cny, 0)} 元`,
    ...asStrArr(cons.hardware).map((h) => `硬件: ${h}`),
    ...asStrArr(cons.software).map((s) => `软件: ${s}`),
  ];
  return {
    title: asStr(t.title),
    major: asStr(t.major),
    keywords: asStrArr(t.keywords),
    background: asStr(t.background),
    problem: asStr(t.problem),
    goals: asStrArr(t.objectives),
    constraints,
    in_scope: [],
    out_of_scope: [],
    risks: [],
  };
}

function topicToConfig(t: AnyMap, run: AnyMap): ConfigState {
  const ds = asArr(t.data_sources)
    .map((x) => (typeof x === "string" ? x : asStr((x as AnyMap).synthetic || (x as AnyMap).todo)))
    .filter(Boolean);
  const topic: TopicConfig = {
    title: asStr(t.title),
    major: asStr(t.major),
    keywords: asStrArr(t.keywords),
    background: asStr(t.background),
    problem: asStr(t.problem),
    goals: asStrArr(t.objectives),
    constraints: asStrArr(t.objectives),
    data_source: ds.join("；") || "种子化合成演示数据（synthetic）",
  };
  const profile = asStr(run.profile, "mock");
  return {
    topic,
    school: asStr(t.school_template, "demo-univ"),
    citation: (asStr(t.citation_style, "gbt7714") === "apa" ? "apa" : "gbt7714") as ConfigState["citation"],
    tier: (profile === "mock" ? "mock" : profile) as ConfigState["tier"],
    seed: asNum(run.seed, 42),
    injectFailure: false,
  };
}

export function adaptProject(raw: unknown): ProjectJson {
  const r = asMap(raw);
  const run = asMap(r.run);
  const topic = asMap(r.topic);
  const design = asMap(r.design);
  const thesis = asMap(r.thesis);
  const meta = asMap(r.meta);

  const claims = mapClaims(asArr(thesis.claims));
  const chapters = mapChapters(asArr(thesis.chapters), claims);
  const metrics = mapMetrics(asArr(design.metrics));
  const runs = mapRuns(asArr(design.runs));
  const experiments = mapExperiments(asArr(design.experiments));
  const artifacts = mapArtifacts(asArr(design.artifacts));
  const stagesDone = asStrArr(meta.stages_done);
  const gatesMap = asMap(meta.gates);
  const { steps, gates } = mapSteps(stagesDone, gatesMap);

  const surveyRaw = asMap(design.survey);
  const archRaw = asMap(design.architecture);
  const scope: ScopeDoc = {
    ...topicToScope(topic),
    in_scope: asStrArr(design.scope ? (design.scope as AnyMap).in_scope : []),
    out_of_scope: asStrArr(design.scope ? (design.scope as AnyMap).out_of_scope : []),
    risks: asArr(design.scope ? (design.scope as AnyMap).risks : []).map((x) => {
      const rk = asMap(x);
      return { risk: asStr(rk.desc), mitigation: asStr(rk.mitigation) };
    }),
  };
  const survey: SurveyDoc = {
    options: asArr(surveyRaw.approaches).map((x) => {
      const a = asMap(x);
      return { name: asStr(a.name), pros: asStrArr(a.pros), cons: asStrArr(a.cons), relevance: asStr(a.relevance) };
    }),
    gaps: asStrArr(surveyRaw.gaps),
    recommendation: asStr(surveyRaw.conclusion),
  };
  const architecture: ArchitectureDoc = {
    modules: asArr(archRaw.modules).map((x) => {
      const m = asMap(x);
      const ifs = asArr(m.interfaces);
      const first = asMap(ifs[0]);
      return { name: asStr(m.name), responsibility: asStr(m.responsibility), tech: asStr(first.contract) };
    }),
    tech_stack: asArr(archRaw.tech_stack).map((x) => {
      const t = asMap(x);
      const cost = asNum(t.cost_cny);
      return { name: asStr(t.choice), cost: cost ? `${cost} 元` : asStr(t.cost_cny) };
    }),
    milestones: asArr(archRaw.milestones).map((x) => {
      const m = asMap(x);
      return { name: asStr(m.goal), acceptance: asStr(m.acceptance) };
    }),
  };
  const interfaces: InterfaceDoc[] = asArr(design.interfaces).map((x) => {
    const i = asMap(x);
    return { name: asStr(i.name), signature: asStr(i.contract), description: `${asStr(i.producer)} → ${asStr(i.consumer)}` };
  });

  const dataSources = asArr(topic.data_sources).map((x, idx) => {
    const kind = typeof x === "string" ? "synthetic" : "synthetic";
    const desc = typeof x === "string" ? x : asStr((x as AnyMap).synthetic || (x as AnyMap).todo || (x as AnyMap).description);
    return { name: `source_${idx + 1}`, kind: kind as "synthetic" | "real", description: desc };
  });

  return {
    meta: {
      run_id: asStr(run.id),
      created_at: asStr(run.created_at),
      updated_at: asStr(run.created_at),
      mode: (asStr(run.mode, "mock")) as ProjectJson["meta"]["mode"],
      seed: asNum(run.seed, 42),
      profile: asStr(run.profile, "mock"),
      steps,
      gates,
    },
    config: topicToConfig(topic, run),
    design: { scope, survey, architecture, interfaces, artifacts, runs, metrics, experiments },
    thesis: {
      chapters,
      claims,
      review: mapReview(asMap(thesis.review)),
      defense: mapDefense(asMap(thesis.defense)),
      citations: mapCitations(asArr(thesis.citations)),
    },
    data_sources: dataSources,
    raw: {
      topic: asMap(r.topic),
      requirements: (asArr(r.requirements) as any[]).map((x) => ({ id: String(asMap(x).id ?? ""), text: asStr(asMap(x).text) })),
      design,
      thesis,
    },
    repro: {
      mode: (asStr(run.mode, "mock")) as ProjectJson["repro"]["mode"],
      seed: asNum(run.seed, 42),
      profile: asStr(run.profile, "mock"),
      steps,
      runs: runs.map((x) => ({ id: x.id, cmd: x.cmd, exit_code: x.exit_code })),
    },
  };
}
