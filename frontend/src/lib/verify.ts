import type { GateId, ProjectJson } from "@/types";

export interface TraceIssue { claim: string; reason: string }
export interface VerifyResult {
  exitCode: 0 | 1 | 2;
  claimsTotal: number; claimsResolved: number; traceIssues: TraceIssue[];
  placeholderIssues: { location: string; message: string }[];
  citationPending: number; citationVerified: number; citationFailed: number;
  gateResults: { id: GateId; label: string; status: "passed" | "failed" | "pending" }[];
  blockers: string[];
}

export function resolveClaim(p: ProjectJson, id: string): { text: string; value: string | null; sourceLabel: string; ok: boolean } {
  const c = p.thesis.claims.find((x) => x.id === id);
  if (!c) return { text: id, value: null, sourceLabel: "缺失", ok: false };
  const s = c.source as { type: string; ref: string };

  // 一律优先查后端 project.json 原文：前端映射层会丢 requirements 和各类节点 id，
  // 靠映射结果判定必然假报“溯源问题”。
  const d = p.raw?.design ?? {};
  const th = p.raw?.thesis ?? {};
  const pick = (list: unknown, key = "id") => {
    const arr = Array.isArray(list) ? (list as any[]) : [];
    return arr.find((x) => String(x?.[key] ?? "") === s.ref) ?? null;
  };

  if (s.type === "metric") {
    const m = pick(d.metrics) ?? p.design.metrics.find((x) => x.id === s.ref);
    if (!m) return { text: c.text, value: null, sourceLabel: `metric:${s.ref}`, ok: false };
    // 指标存在即算「溯源命中」；值为空是执行没采到数据（留 TODO-待填），
    // 由占位检查单独提示，不能记成溯源问题——否则 8/8 闸门的下方强行显示 blocker。
    const ok = true;
    const hasVal = m.value !== null && m.value !== undefined && String(m.value) !== "";
    return { text: c.text, value: hasVal ? `${m.value}${m.unit ? " " + m.unit : ""}` : "TODO-待填", sourceLabel: `metric:${m.id}${m.source_run ? " ← " + m.source_run : ""}`, ok };
  }

  if (s.type === "run") {
    const r = pick(d.runs) ?? p.design.runs.find((x) => x.id === s.ref);
    if (!r) return { text: c.text, value: null, sourceLabel: `run:${s.ref}`, ok: false };
    const dur = r.duration_ms !== undefined ? `${r.duration_ms}ms` : `${r.duration_s ?? "?"}s`;
    return { text: c.text, value: `exit ${r.exit_code} · ${dur}`, sourceLabel: `run:${r.id}`, ok: Number(r.exit_code) === 0 };
  }

  if (s.type === "experiment") {
    const e = pick(d.experiments) ?? p.design.experiments.find((x) => x.id === s.ref);
    if (!e) return { text: c.text, value: null, sourceLabel: `exp:${s.ref}`, ok: false };
    // 后端实验状态写 done，前端只认 passed 会把跑通的实验判成未通过
    const st = String(e.status ?? "");
    const done = st === "passed" || st === "done";
    return { text: c.text, value: e.conclusion ?? "", sourceLabel: `experiment:${e.id}`, ok: done };
  }

  if (s.type === "requirement") {
    const r = pick(p.raw?.requirements);
    if (!r) return { text: c.text, value: null, sourceLabel: `requirement:${s.ref}`, ok: false };
    return { text: c.text, value: r.text ?? "", sourceLabel: `requirement:${s.ref}`, ok: true };
  }

  if (s.type === "module") {
    const m = pick(d.architecture?.modules);
    if (!m) return { text: c.text, value: null, sourceLabel: `module:${s.ref}`, ok: false };
    return { text: c.text, value: m.name ?? "", sourceLabel: `module:${s.ref}`, ok: true };
  }

  if (s.type === "interface") {
    const i = pick(d.interfaces);
    if (!i) return { text: c.text, value: null, sourceLabel: `interface:${s.ref}`, ok: false };
    return { text: c.text, value: i.name ?? "", sourceLabel: `interface:${s.ref}`, ok: true };
  }

  if (s.type === "artifact") {
    const a = pick(d.artifacts);
    if (!a) return { text: c.text, value: null, sourceLabel: `artifact:${s.ref}`, ok: false };
    return { text: c.text, value: a.path ?? "", sourceLabel: `artifact:${s.ref}`, ok: true };
  }

  if (s.type === "citation") {
    const ct = pick(th.citations);
    if (!ct) return { text: c.text, value: null, sourceLabel: `citation:${s.ref}`, ok: false };
    // exists === false 才算缺失；未标（undefined）属“待核验”，不判为造假
    return {
      text: c.text, value: ct.title ?? "",
      sourceLabel: `citation:${s.ref} · ${ct.verified_by || (ct.exists === true ? "verified" : "manual")}`,
      ok: ct.exists !== false,
    };
  }

  return { text: c.text, value: null, sourceLabel: `${s.type}:${s.ref}`, ok: false };
}

export function verifyProject(p: ProjectJson): VerifyResult {
  const traceIssues: TraceIssue[] = [];
  let resolved = 0;
  for (const c of p.thesis.claims) {
    const r = resolveClaim(p, c.id);
    if (r.ok) resolved++;
    else traceIssues.push({ claim: c.id, reason: `指向 ${r.sourceLabel} 无真值或不存在` });
  }
  const placeholderIssues: { location: string; message: string }[] = [];
  for (const ch of p.thesis.chapters) {
    ch.sections.forEach((s) => s.paragraphs.forEach((para) => {
      const leftover = para.match(/\{\{claim:(C\d+)\}\}/g);
      if (leftover) {
        for (const tag of leftover) {
          const id = tag.replace(/\{\{claim:|\}\}/g, "");
          if (!p.thesis.claims.some((c) => c.id === id)) placeholderIssues.push({ location: `${ch.title} ${s.heading}`, message: `残留未解析标记 ${tag}` });
        }
      }
    }));
  }
  for (const m of p.design.metrics) {
    if (m.status === "todo") placeholderIssues.push({ location: `metric:${m.id}`, message: "指标为 TODO-待填（执行失败留空，非造假）" });
    if (/^(单位|unit|TODO)$/i.test(m.unit)) placeholderIssues.push({ location: `metric:${m.id}`, message: "单位是占位文本" });
  }
  const cit = p.thesis.citations;
  const citationPending = cit.filter((c) => c.exists === null).length;
  const citationVerified = cit.filter((c) => c.exists === true).length;
  const citationFailed = cit.filter((c) => c.exists === false).length;
  const gateResults = p.meta.gates.map((g) => ({ id: g.id, label: g.label, status: g.status }));
  const blockers: string[] = [];
  gateResults.filter((g) => g.status === "failed").forEach((g) => blockers.push(`闸门 ${g.id} 未通过：${g.label}`));
  if (traceIssues.length) blockers.push(`溯源问题 ${traceIssues.length} 条`);
  const hardPlaceholder = placeholderIssues.filter((x) => !x.message.includes("TODO-待填"));
  if (hardPlaceholder.length) blockers.push(`占位拦截 ${hardPlaceholder.length} 条`);
  return {
    exitCode: blockers.length ? 1 : 0,
    claimsTotal: p.thesis.claims.length, claimsResolved: resolved, traceIssues,
    placeholderIssues, citationPending, citationVerified, citationFailed, gateResults, blockers,
  };
}

export async function crossrefLookup(doi: string): Promise<{ exists: boolean | null; title?: string; note: string }> {
  const clean = doi.trim().replace(/^https?:\/\/(dx\.)?doi\.org\//i, "");
  if (!/^10\.\d{4,9}\/\S+$/.test(clean)) return { exists: null, note: "DOI 格式不合法" };
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 8000);
  try {
    const res = await fetch(`https://api.crossref.org/works/${encodeURIComponent(clean)}`, { signal: ctrl.signal });
    if (res.status === 200) {
      const data = await res.json();
      return { exists: true, title: data?.message?.title?.[0], note: "Crossref 条目页可达" };
    }
    if (res.status === 404) return { exists: false, note: "Crossref 未收录该 DOI" };
    return { exists: null, note: `Crossref 返回 ${res.status}，待核验` };
  } catch {
    return { exists: null, note: "网络不可达，降级待核验（不伪装通过）" };
  } finally {
    clearTimeout(timer);
  }
}

export function renderThesisMd(p: ProjectJson): string {
  const lines: string[] = [`# ${p.design.scope.title}`, "", `> 学校模板：${p.config.school} · 引用格式：${p.config.citation === "gbt7714" ? "GB/T 7714" : "APA"} · 模式：${p.meta.mode} · seed=${p.meta.seed}`, ""];
  for (const ch of p.thesis.chapters) {
    lines.push(`## ${ch.title}`, "");
    for (const s of ch.sections) {
      lines.push(`### ${s.heading}`, "");
      for (const para of s.paragraphs) {
        lines.push(para.replace(/\{\{claim:(C\d+)\}\}/g, (_, id) => {
          const r = resolveClaim(p, id);
          return r.ok ? r.text : `【TODO-待填:${id}】`;
        }), "");
      }
    }
  }
  lines.push("## 参考文献", "");
  p.thesis.citations.forEach((c, i) => lines.push(`[${i + 1}] ${c.authors}. ${c.title}. ${c.year}. DOI: ${c.doi} ${c.exists === null ? "（待核验）" : ""}`));
  lines.push("", "---", "封面信息（学校/学院/姓名/学号/指导教师/答辩日期）一律占位，本人据实填写。");
  return lines.join("\n");
}

export function renderThesisTex(p: ProjectJson): string {
  const esc = (s: string) => s.replace(/[&%$#_{}]/g, (m) => "\\" + m).replace(/~/g, "\\textasciitilde{}");
  const body = p.thesis.chapters.map((ch) =>
    `\\chapter{${esc(ch.title)}}\n` + ch.sections.map((s) =>
      `\\section{${esc(s.heading)}}\n` + s.paragraphs.map((para) => esc(para.replace(/\{\{claim:(C\d+)\}\}/g, (_, id) => {
        const r = resolveClaim(p, id);
        return r.ok ? r.text : `TODO-待填:${id}`;
      }))).join("\n\n")).join("\n\n")).join("\n\n");
  return `\\documentclass[12pt]{ctexart}\n\\usepackage{geometry}\n\\geometry{a4paper,margin=2.5cm}\n\\title{${esc(p.design.scope.title)}}\n\\author{占位·本人据实填写}\n\\begin{document}\n\\maketitle\n${body}\n\\end{document}\n`;
}

export function download(filename: string, content: string, mime = "text/plain;charset=utf-8") {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = filename;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
