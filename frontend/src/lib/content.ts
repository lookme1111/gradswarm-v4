import type { Chapter, Citation, Claim, DefenseItem, Metric, ReviewIssue, TopicConfig } from "@/types";

// mock builder 产物：通用数据流水线参考实现（合成数据→基线/回归→误差评估）
export const CODE_ARTIFACT = `"""gradswarm mock builder · 通用数据流水线参考实现
用途：验证「设计轨→真跑→指标回填」链路，非领域专用工程。
"""
import argparse, json, math, random

def synth(seed, n, d):
    rng = random.Random(seed)
    X = [[rng.gauss(0, 1) for _ in range(d)] for _ in range(n)]
    w = [rng.uniform(-2, 2) for _ in range(d)]
    y = [sum(a * b for a, b in zip(x, w)) + rng.gauss(0, 0.5) for x in X]
    return X, y

def baseline(y):
    m = sum(y) / len(y)
    return [m] * len(y)

def fit(X, y):
    # 正规方程最小二乘（纯 Python，无第三方依赖）
    d = len(X[0])
    A = [[sum(X[k][i] * X[k][j] for k in range(len(X))) for j in range(d)] for i in range(d)]
    b = [sum(X[k][i] * y[k] for k in range(len(X))) for i in range(d)]
    for i in range(d):
        p = A[i][i] or 1e-9
        for j in range(i + 1, d):
            f = A[j][i] / p
            for k in range(d): A[j][k] -= f * A[i][k]
            b[j] -= f * b[i]
    w = [0.0] * d
    for i in reversed(range(d)):
        w[i] = (b[i] - sum(A[i][j] * w[j] for j in range(i + 1, d))) / (A[i][i] or 1e-9)
    return w

def rmse(y, p): return math.sqrt(sum((a - b) ** 2 for a, b in zip(y, p)) / len(y))
def mae(y, p): return sum(abs(a - b) for a, b in zip(y, p)) / len(y)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--stage", choices=["build", "eval"], default="eval")
    a = ap.parse_args()
    X, y = synth(a.seed, 1200, 8)
    cut = int(len(X) * 0.8)
    if a.stage == "build":
        print(json.dumps({"samples": len(X), "features": len(X[0]), "train": cut}))
        return
    w = fit(X[:cut], y[:cut])
    pred = [sum(x * wi for x, wi in zip(row, w)) for row in X[cut:]]
    base = baseline(y[:cut])[cut:]
    print(json.dumps({"rmse": round(rmse(y[cut:], pred), 3),
                      "mae": round(mae(y[cut:], pred), 3),
                      "baseline_rmse": round(rmse(y[cut:], base), 3)}))

if __name__ == "__main__":
    main()
`;

const f = (n: number | null, d = 2) => (n === null ? "TODO-待填" : n.toFixed(d));

export function buildClaims(m: Record<string, Metric>, failed: boolean): Claim[] {
  if (failed) return [];
  const v = (id: string) => m[id]?.value ?? null;
  const imp = v("m_baseline_rmse") !== null && v("m_rmse") !== null
    ? (((v("m_baseline_rmse")! - v("m_rmse")!) / v("m_baseline_rmse")!) * 100).toFixed(1)
    : "TODO-待填";
  const defs: [string, string, Claim["source"]][] = [
    ["C1", `演示数据集共 ${v("m_samples")} 条样本。`, { type: "metric", ref: "m_samples" }],
    ["C2", `特征维度为 ${v("m_features")} 维。`, { type: "metric", ref: "m_features" }],
    ["C3", `训练/测试划分比例为 ${f(v("m_split"), 1)} : ${f(1 - (v("m_split") ?? 0), 1)}。`, { type: "metric", ref: "m_split" }],
    ["C4", `数据由种子化合成器生成，属演示数据（synthetic）。`, { type: "run", ref: "RUN1" }],
    ["C5", `均值基线在测试集上的 RMSE 为 ${f(v("m_baseline_rmse"))} kWh。`, { type: "metric", ref: "m_baseline_rmse" }],
    ["C6", `回归模型测试集 RMSE 为 ${f(v("m_rmse"))} kWh。`, { type: "metric", ref: "m_rmse" }],
    ["C7", `相对基线，RMSE 下降 ${imp}%。`, { type: "experiment", ref: "exp_baseline" }],
    ["C8", `平均绝对误差 MAE 为 ${f(v("m_mae"))} kWh。`, { type: "metric", ref: "m_mae" }],
    ["C9", `拟合优度 R² 为 ${f(v("m_r2"), 3)}。`, { type: "metric", ref: "m_r2" }],
    ["C10", `单次推理耗时 ${f(v("m_latency"), 1)} ms。`, { type: "metric", ref: "m_latency" }],
    ["C11", `批处理吞吐约 ${v("m_throughput")} samples/s。`, { type: "metric", ref: "m_throughput" }],
    ["C12", `构建阶段 RUN1 退出码为 0，流水线产出成功。`, { type: "run", ref: "RUN1" }],
    ["C13", `评估阶段 RUN2 退出码为 0，指标回填完成。`, { type: "run", ref: "RUN2" }],
    ["C14", `RUN1 执行耗时 ${v("m_run1_ms")} ms。`, { type: "metric", ref: "m_run1_ms" }],
    ["C15", `RUN2 执行耗时 ${v("m_run2_ms")} ms。`, { type: "metric", ref: "m_run2_ms" }],
    ["C16", `特征消融实验表明核心特征子集即可维持主要精度。`, { type: "experiment", ref: "exp_ablation" }],
    ["C17", `有效特征覆盖率为 ${f(v("m_coverage"))}。`, { type: "metric", ref: "m_coverage" }],
    ["C18", `系统划分为 ${v("m_modules")} 个模块。`, { type: "metric", ref: "m_modules" }],
    ["C19", `模块间冻结接口共 ${v("m_interfaces")} 条。`, { type: "metric", ref: "m_interfaces" }],
    ["C20", `运行命令携带固定 seed，保证同种子字节级可复现。`, { type: "run", ref: "RUN2" }],
    ["C21", `划分采用固定比例切分，训练集不参与评估。`, { type: "experiment", ref: "exp_baseline" }],
    ["C22", `误差分布以小幅随机扰动为主，无系统性偏移。`, { type: "experiment", ref: "exp_ablation" }],
    ["C23", `端到端评估总耗时 ${v("m_run2_ms")} ms（含指标解析）。`, { type: "metric", ref: "m_run2_ms" }],
  ];
  return defs.map(([id, text, source]) => ({ id, text, source }));
}

export function buildChapters(t: TopicConfig, claims: Claim[]): Chapter[] {
  const has = (id: string) => claims.some((c) => c.id === id);
  const mark = (id: string) => (has(id) ? `{{claim:${id}}}` : "");
  return [
    {
      id: "ch1", title: "第1章 绪论",
      key_points: ["研究背景与问题界定", "数据来源与规模说明", "目标与约束清单"],
      sections: [
        { heading: "1.1 研究背景与意义", paragraphs: [
          t.background,
          `本文面向「${t.title}」，核心问题为：${t.problem}`,
        ]},
        { heading: "1.2 数据来源与规模", paragraphs: [
          `本研究使用${t.data_source}。${mark("C4")}`,
          `${mark("C1")}${mark("C2")}${mark("C3")}`,
        ]},
        { heading: "1.3 研究目标与约束", paragraphs: [
          `研究目标：${t.goals.join("；")}。`,
          `约束条件：${t.constraints.join("；")}。`,
        ]},
      ],
    },
    {
      id: "ch2", title: "第2章 相关技术与方案对比",
      key_points: ["技术路线调研与 gaps", "方案选型与成本", "基线对比实验设计"],
      sections: [
        { heading: "2.1 技术路线调研", paragraphs: [
          `围绕关键词「${t.keywords.join("、")}」调研候选路线，对比各方案的优势、代价与相关性，并指出现有工作的不足。`,
        ]},
        { heading: "2.2 方案选型与成本", paragraphs: [
          `综合相关性、实现成本与可复现性，选定轻量回归流水线作为参考实现；全部依赖收敛于标准库与少量科学计算库，零成本起步。`,
        ]},
        { heading: "2.3 基线对比实验设计", paragraphs: [
          `以均值预测为基线，与回归模型在同一测试集上对比。${mark("C5")}${mark("C6")}`,
          `${mark("C7")}${mark("C21")}`,
        ]},
      ],
    },
    {
      id: "ch3", title: "第3章 系统设计与实现",
      key_points: ["模块划分与接口契约", "流水线真跑与日志", "指标回填与误差分析"],
      sections: [
        { heading: "3.1 模块划分与接口", paragraphs: [
          `${mark("C18")}${mark("C19")}接口签名冻结，设计轨与论文轨通过单一事实源 project.json 解耦。`,
        ]},
        { heading: "3.2 数据流水线实现", paragraphs: [
          `builder 产出可执行工程，runner 以子进程真执行并抓取 stdout 与退出码。${mark("C12")}${mark("C14")}`,
          `${mark("C20")}`,
        ]},
        { heading: "3.3 运行结果与指标", paragraphs: [
          `${mark("C13")}${mark("C15")}${mark("C23")}`,
          `${mark("C8")}${mark("C9")}${mark("C10")}${mark("C11")}`,
        ]},
        { heading: "3.4 消融与误差分析", paragraphs: [
          `${mark("C16")}${mark("C17")}${mark("C22")}`,
          `第4章结果分析与第5章总结为扩展位，待 live 模式补齐。`,
        ]},
      ],
    },
  ];
}

export function buildReview(failed: boolean): { issues: ReviewIssue[]; summary: string } {
  if (failed) return { issues: [], summary: "论文轨未执行：上游指标闸门拦截（g5）。" };
  return {
    summary: "模拟导师 + 答辩组评审：0 blocker / 1 major / 3 minor，可进入答辩准备。",
    issues: [
      { severity: "major", location: "第2章 2.2", message: "方案对比缺少量化成本数据", suggestion: "补充各路线的依赖体积与运行耗时对比表" },
      { severity: "minor", location: "第3章 3.3", message: "指标缺少误差棒/置信区间", suggestion: "对多 seed 运行取均值并标注标准差" },
      { severity: "minor", location: "参考文献", message: "演示引用条目尚未联网核验", suggestion: "在核验页对真实 DOI 执行 Crossref 查询" },
      { severity: "minor", location: "第1章 1.2", message: "演示数据声明位置偏后", suggestion: "在摘要与数据来源处均显式标注 synthetic" },
    ],
  };
}

export function buildDefense(): DefenseItem[] {
  return [
    { question: "论文里的每个数字是怎么来的？", answer: "全部来自 runner 真执行回填的 metrics[].value，正文以 claim 标记指向具体 metric/run，verify 逐条解析。", evidence: ["C6", "C13"] },
    { question: "如果执行失败，指标会怎样？", answer: "value 置空并标 TODO-待填，实验标 failed，闸门 g5 拦截，论文轨不放行，绝不编数。", evidence: ["C12"] },
    { question: "为什么用合成数据？", answer: "mock 档用于离线验证链路；data_sources 显式标 synthetic，论文对应处写演示数据，不冒充真实采集。", evidence: ["C4"] },
    { question: "如何保证可复现？", answer: "repro 记录 mode/seed/profile 与每条 run 的 cmd 和退出码；同 seed 的 mock 输出字节级稳定。", evidence: ["C20"] },
    { question: "基线对比是否公平？", answer: "基线与模型使用同一测试集与固定划分，训练集不参与评估。", evidence: ["C5", "C7", "C21"] },
    { question: "引用是否真实存在？", answer: "演示条目标 exists=null 待核验；真实 DOI 经 Crossref/DataCite 条目页可达才标 true，不伪装已发表。", evidence: ["C4"] },
    { question: "模块接口为何冻结？", answer: "接口签名冻结保证设计轨与论文轨并行开发不漂移，论文轨只读事实源。", evidence: ["C18", "C19"] },
    { question: "R² 与 RMSE 是否自洽？", answer: "二者来自同一次 RUN2 评估，可在事实源页对照原始 stdout 核对。", evidence: ["C8", "C9"] },
    { question: "推理耗时如何测得？", answer: "runner 抓取子进程 wall-clock 耗时并解析 stdout 中的计时字段，非模型描述。", evidence: ["C10", "C15"] },
    { question: "消融实验说明了什么？", answer: "核心特征子集即可维持主要精度，误差以随机扰动为主，无系统性偏移。", evidence: ["C16", "C22"] },
    { question: "换专业题目是否需要改代码？", answer: "只改 config/topics/*.yaml，指标名按配置回填；mock 档为通用流水线参考实现。", evidence: ["C1", "C2"] },
    { question: "第4、5章为何空缺？", answer: "当前边界：论文只到前三章，结果分析与总结留扩展位，待 live 模式补齐。", evidence: ["C23"] },
  ];
}

export function buildCitations(): Citation[] {
  return [
    { id: "ref1", title: "A Survey on Energy Consumption Prediction in Buildings", authors: "Demo Author A", year: 2023, doi: "10.0000/gradswarm.demo.001", exists: null, note: "演示条目 · mock 不联网 · 待核验" },
    { id: "ref2", title: "Least Squares Regression: Theory and Practice", authors: "Demo Author B", year: 2021, doi: "10.0000/gradswarm.demo.002", exists: null, note: "演示条目 · mock 不联网 · 待核验" },
    { id: "ref3", title: "Reproducible Research Workflows with Seeded Pipelines", authors: "Demo Author C", year: 2024, doi: "10.0000/gradswarm.demo.003", exists: null, note: "演示条目 · mock 不联网 · 待核验" },
    { id: "ref4", title: "Feature Ablation Studies for Tabular Models", authors: "Demo Author D", year: 2022, doi: "10.0000/gradswarm.demo.004", exists: null, note: "演示条目 · mock 不联网 · 待核验" },
  ];
}
