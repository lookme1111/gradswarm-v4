import { createFileRoute } from "@tanstack/react-router";
import { Shell } from "@/components/Shell";
import { FlowDiagram } from "@/components/FlowDiagram";

export const Route = createFileRoute("/flow")({ component: FlowPage });

function FlowPage() {
  return (
    <Shell>
      <div className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6">
        <header className="mb-4">
          <p className="label-tag mb-1">process · 过程图</p>
          <h1 className="font-display text-xl font-bold tracking-tight text-foreground">从题目到论文的过程图</h1>
          <p className="mt-1.5 max-w-3xl text-sm text-muted-foreground">
            起点 → 目标 → 调研 → 架构 → 产物 → 证据 → 论文 → 闸门，每一跳都标出数据来自哪个字段；空值显示「待填」，不放占位假数据。
          </p>
        </header>
        <FlowDiagram />
      </div>
    </Shell>
  );
}
