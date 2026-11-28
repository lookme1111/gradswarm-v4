// gradswarm 共享契约：project.json 字段名冻结，组件一律 import type 使用
export type AgentId =
  | "orchestrator" | "scope" | "survey" | "architect" | "builder"
  | "runner" | "writer" | "reviewer" | "defender";
export type GateId = "g1" | "g2" | "g3" | "g4" | "g5" | "g6" | "g7" | "g8";
export type ModelTier = "mock" | "gemini_free" | "groq_free" | "ollama" | "openai_any";
export type CitationStyle = "gbt7714" | "apa";
export type Track = "design" | "thesis" | "core";

export interface TopicConfig {
  title: string;
  major: string;
  keywords: string[];
  background: string;
  problem: string;
  goals: string[];
  constraints: string[];
  data_source: string;
}

export interface ConfigState {
  topic: TopicConfig;
  school: string;
  citation: CitationStyle;
  tier: ModelTier;
  seed: number;
  injectFailure: boolean;
}

export interface Metric {
  id: string; name: string; value: number | null; unit: string;
  source_run: string; status: "ok" | "todo";
}
export interface RunRecord {
  id: string; cmd: string; exit_code: number; duration_ms: number;
  stdout: string[]; log_path: string; status: "passed" | "failed";
}
export interface Experiment {
  id: string; name: string; conclusion: string; status: "passed" | "failed";
}
export interface ClaimSource {
  type: "metric" | "run" | "experiment" | "requirement" | "module" | "interface" | "artifact" | "citation";
  ref: string;
}
export interface Claim {
  id: string; text: string;
  source: ClaimSource;
}
export interface Chapter {
  id: string; title: string;
  sections: { heading: string; paragraphs: string[] }[];
  key_points: string[];
}
export interface ReviewIssue {
  severity: "blocker" | "major" | "minor";
  location: string; message: string; suggestion: string;
}
export interface DefenseItem { question: string; answer: string; evidence: string[] }
export interface Citation {
  id: string; title: string; authors: string; year: number;
  doi: string; exists: boolean | null; note: string;
}
export interface Artifact { path: string; kind: "code" | "log" | "figure" | "thesis"; content?: string }

export interface ScopeDoc {
  title: string; major: string; keywords: string[]; background: string;
  problem: string; goals: string[]; constraints: string[];
  in_scope: string[]; out_of_scope: string[];
  risks: { risk: string; mitigation: string }[];
}
export interface SurveyOption { name: string; pros: string[]; cons: string[]; relevance: string }
export interface SurveyDoc { options: SurveyOption[]; gaps: string[]; recommendation: string }
export interface ModuleDoc { name: string; responsibility: string; tech: string }
export interface ArchitectureDoc {
  modules: ModuleDoc[];
  tech_stack: { name: string; cost: string }[];
  milestones: { name: string; acceptance: string }[];
}
export interface InterfaceDoc { name: string; signature: string; description: string }

export interface StepRecord {
  name: string; status: "passed" | "failed" | "pending" | "skipped";
  rework_rounds: number; started_at: string; finished_at: string;
}
export interface GateRecord { id: GateId; label: string; status: "passed" | "failed" | "pending" }

export interface ProjectJson {
  meta: {
    run_id: string; created_at: string; updated_at: string;
    mode: ModelTier; seed: number; profile: string;
    steps: StepRecord[]; gates: GateRecord[];
  };
  config: ConfigState;
  design: {
    scope: ScopeDoc;
    survey: SurveyDoc;
    architecture: ArchitectureDoc;
    interfaces: InterfaceDoc[];
    artifacts: Artifact[];
    runs: RunRecord[];
    metrics: Metric[];
    experiments: Experiment[];
  };
  thesis: {
    chapters: Chapter[];
    claims: Claim[];
    review: { issues: ReviewIssue[]; summary: string };
    defense: DefenseItem[];
    citations: Citation[];
  };
  data_sources: { name: string; kind: "synthetic" | "real"; description: string }[];
  repro: { mode: ModelTier; seed: number; profile: string; steps: StepRecord[]; runs: { id: string; cmd: string; exit_code: number }[] };
  /** 后端 project.json 原样片段：前端类型未覆盖的字段（requirements、各类 id、citation.exists）走这里查，避免映射丢失导致核验假报错 */
  raw?: {
    topic?: Record<string, any>;
    requirements?: { id: string; text: string }[];
    design?: Record<string, any>;
    thesis?: Record<string, any>;
  };
}

export type Phase = "idle" | "running" | "done" | "blocked";
export type AgentStatus = "pending" | "running" | "passed" | "failed" | "rework";
export interface AgentRunState { id: AgentId; status: AgentStatus; rounds: number }
export interface GateRunState { id: GateId; label: string; status: "pending" | "passed" | "failed" }
export interface LogLine { id: number; time: string; level: "info" | "ok" | "warn" | "err" | "cmd"; text: string }
