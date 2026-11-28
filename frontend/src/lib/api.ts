// 后端 REST API 对接层（gradswarm Python 服务）。
//
// 约定：API_BASE 为空时走相对路径 /api —— dev 时经 vite proxy 转发到
// 127.0.0.1:8765，构建产物由 Python 后端同源 serve 时直接命中。
const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, init);
  } catch (e) {
    throw new ApiError(0, "无法连接后端服务（请确认已启动 python webapp/server.py）");
  }
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const d = (await res.json()) as { error?: string };
      msg = d.error || msg;
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, msg);
  }
  return (await res.json()) as T;
}

function qs(params: Record<string, string | number | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") p.set(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
};

// --------------------------------------------------------------------------- //
// 类型（对应后端返回）
// --------------------------------------------------------------------------- //

export interface DomainInfo {
  id: string;
  name: string;
  title?: string;
  label?: string;
  description?: string;
  icon?: string;
  [k: string]: unknown;
}

export interface WizardStepSpec {
  id: string;
  title: string;
  question: string;
  field: string;
  type: "choice" | "multi" | "text" | "rating";
  required?: boolean;
  options?: Array<{ id: string; name: string; description?: string }>;
  placeholder?: string;
}

export interface DomainDetail {
  id: string;
  name: string;
  label?: string;
  description?: string;
  default_degree?: string;
  default_major?: string;
  wizard?: { steps?: WizardStepSpec[] };
  optimization_components?: Array<{ id: string; name: string; description?: string; category?: string; recommended?: boolean }>;
  skills?: unknown[];
  [k: string]: unknown;
}

export interface ModelProfile {
  name: string;
  label: string;
  provider: string;
  is_mock: boolean;
  keyless?: boolean;
  model: string;
  model_default: string;
  base_url: string;
  base_url_env: string;
  api_key_env: string;
  model_env: string;
  key_configured: boolean;
  key_masked: string;
  active: boolean;
  // 编辑时前端暂存用户输入的 key（后端只回掩码，不回完整值）
  api_key?: string;
}

export interface ModelsSnapshot {
  profiles: ModelProfile[];
  default_profile: string;
}

export interface ModelTestResult {
  ok: boolean;
  latency_ms?: number;
  model?: string;
  error?: string;
}

export type SkillDomain = "any" | "web" | "ic" | "other";

export interface SkillItem {
  id: string;
  name: string;
  description: string;
  domain: SkillDomain;
  rules: string[];
  enabled: boolean;
  builtin?: boolean;
}

export interface AgentItem {
  id: string;
  name: string;
  description: string;
  track: string;
  model_profile: string;
  skills: string[];
  system_prompt: string;
  enabled: boolean;
  builtin?: boolean;
}

export interface RegistrySnapshot {
  skills: SkillItem[];
  agents: AgentItem[];
}

export interface LiteratureItem {  title: string;
  authors: string[];
  venue: string;
  year: number | null;
  doi: string;
  url: string;
  verified_by: string;
}

export interface LiteratureResult {
  results: LiteratureItem[];
  errors: Record<string, string>;
}

export interface RunSummary {
  run_id: string;
  path?: string;
  has_project: boolean;
  title?: string;
  major?: string;
  mode?: string;
  profile?: string;
  stage?: string;
  stages_done?: string[];
  gates?: Record<string, string>;
  counts?: Record<string, number>;
  artifacts?: unknown[];
  mtime?: number;
  error?: string;
}

export interface TaskSnapshot {
  id: string;
  title: string;
  status: "running" | "done" | "error";
  returncode: number | null;
  started_at: number;
  finished_at: number | null;
  output: Array<{ ts: number; line: string }>;
}

// --------------------------------------------------------------------------- //
// 具体接口
// --------------------------------------------------------------------------- //

export function listRuns() {
  return api.get<{ runs: RunSummary[] }>("/api/runs");
}

export function getRun(runId: string) {
  return api.get<Record<string, unknown>>(`/api/run${qs({ id: runId })}`);
}

export function listTopics() {
  return api.get<{ topics: Array<{ id: string; file: string; title: string; major: string; degree: string }> }>("/api/topics");
}

export function listDomains() {
  return api.get<{ domains: DomainInfo[] }>("/api/domains");
}

export function getDomain(id: string) {
  return api.get<DomainDetail>(`/api/domain${qs({ id })}`);
}

export function wizardGenerate(body: {
  domain_id: string;
  answers: Record<string, unknown>;
  run_id?: string;
  mode: string;
  seed: number;
}) {
  return api.post<{
    ok: boolean;
    run_id: string;
    topic_id: string;
    title: string;
    major: string;
    degree: string;
    topic_file: string;
    objectives: string[];
    keywords: string[];
  }>("/api/wizard/generate", body);
}

export function listModels() {
  return api.get<ModelsSnapshot>("/api/models");
}

export function saveModel(body: { name: string; base_url?: string; api_key?: string; model?: string }) {
  return api.post<{ ok: boolean } & ModelsSnapshot>("/api/models/save", body);
}

export function testModel(name: string) {
  return api.get<ModelTestResult>(`/api/models/test${qs({ name })}`);
}

export interface ProbeResult {
  ok: boolean;
  model?: string;
  base_url?: string;
  latency_ms?: number;
  reply?: string;
  error?: string;
}

/** 用还没保存的参数先探一次，测通再存；key 留空时后端复用当前档位已存的 key。 */
export function probeModel(body: { name?: string; base_url: string; api_key?: string; model: string }) {
  return api.post<ProbeResult>("/api/models/probe", body);
}

/** 拉取端点真实可用的模型 id 列表（GET {base}/models）。 */
export function remoteModels(params: { base_url?: string; api_key?: string; name?: string }) {
  return api.get<{ ok: boolean; models: string[]; count?: number; error?: string }>(
    `/api/models/remote${qs(params)}`
  );
}

export function activateModel(name: string) {
  return api.post<{ ok: boolean } & ModelsSnapshot>("/api/models/activate", { name });
}

export function listRegistry() {
  return api.get<RegistrySnapshot>("/api/skills");
}

export function saveSkill(body: Partial<SkillItem> & { name: string }) {
  return api.post<{ ok: boolean } & RegistrySnapshot>("/api/skills/save", body);
}

export function deleteSkill(id: string) {
  return request<{ ok: boolean } & RegistrySnapshot>(
    `/api/skills/delete${qs({ id })}`,
    { method: "DELETE" }
  );
}

export function saveAgent(body: Partial<AgentItem> & { name: string }) {
  return api.post<{ ok: boolean } & RegistrySnapshot>("/api/agents/save", body);
}

export function deleteAgent(id: string) {
  return request<{ ok: boolean } & RegistrySnapshot>(
    `/api/agents/delete${qs({ id })}`,
    { method: "DELETE" }
  );
}

export function literatureSearch(query: string, sources?: string, limit?: number) {  return api.get<LiteratureResult>(
    `/api/literature/search${qs({ query, source: sources, limit })}`
  );
}

export function literatureSave(body: { query: string; sources?: string; limit?: number; run_id?: string }) {
  return api.post<{ query: string; results: LiteratureItem[]; saved?: boolean }>("/api/literature/save", body);
}

export function execCommand(body: {
  command: string;
  run_id?: string;
  mock: boolean;
  profile?: string;
  topic?: string;
  seed?: number;
}) {
  return api.post<{ task_id: string; command: string; run_id: string }>("/api/exec", body);
}

export function getTask(taskId: string) {
  return api.get<TaskSnapshot>(`/api/task${qs({ id: taskId })}`);
}

export function listTasks() {
  return api.get<{ tasks: TaskSnapshot[] }>("/api/tasks");
}

export function fileUrl(runId: string, path: string): string {
  return `${API_BASE}/api/file${qs({ run: runId, path })}`;
}

/** 读取 SSE 日志流，逐行回调；返回后表示流已结束（done 或连接中断）。 */
export async function streamTaskLog(
  taskId: string,
  onLine: (line: string) => void,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/task/stream${qs({ id: taskId })}`, { signal });
  if (!res.ok || !res.body) return;
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let idx: number;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const event = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      const lines = event.split("\n");
      const eventLine = lines.find((l) => l.startsWith("event: "));
      const dataLine = lines.find((l) => l.startsWith("data: "));
      if (eventLine?.trim() === "event: done") return;
      if (dataLine) {
        try {
          const obj = JSON.parse(dataLine.slice(6)) as { ts?: number; line?: string };
          if (obj.line != null) onLine(obj.line);
        } catch {
          /* ignore malformed line */
        }
      }
    }
  }
}
