import { createFileRoute } from "@tanstack/react-router";
import { Shell } from "@/components/Shell";
import { ConfigPanel } from "@/components/ConfigPanel";
import { PipelineBoard } from "@/components/PipelineBoard";
import { TerminalLog } from "@/components/TerminalLog";

export const Route = createFileRoute("/")({ component: WorkbenchPage });

function WorkbenchPage() {
  return (
    <Shell>
      <div className="mx-auto w-full max-w-7xl px-4 pt-4 pb-20 sm:px-6 lg:flex lg:h-[calc(100vh-var(--shell-header-h))] lg:min-h-[540px] lg:flex-col lg:pb-4">
        <header className="reveal mb-3 flex flex-none flex-wrap items-baseline gap-x-3 gap-y-1">
          <p className="label-tag shrink-0">single source of truth · design × thesis</p>
          <h1 className="font-display text-xl font-bold tracking-tight sm:text-2xl">
            给一个题目，产出<span className="text-track-design">真能跑的工程</span> + <span className="text-track-thesis">数字可溯源的论文</span>
          </h1>
        </header>
        <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)]">
          <div className="min-h-0 min-w-0 lg:h-full">
            <ConfigPanel />
          </div>
          <div className="flex min-h-0 min-w-0 flex-col gap-4">
            <div className="min-h-0 lg:max-h-[54%] lg:overflow-y-auto">
              <PipelineBoard />
            </div>
            <div className="flex min-h-[220px] flex-1 flex-col lg:min-h-0">
              <TerminalLog />
            </div>
          </div>
        </div>
      </div>
    </Shell>
  );
}
