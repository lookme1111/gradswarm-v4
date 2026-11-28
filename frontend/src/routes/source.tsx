import { createFileRoute } from "@tanstack/react-router";
import { Shell } from "@/components/Shell";
import { SourceExplorer } from "@/components/SourceExplorer";

export const Route = createFileRoute("/source")({ component: SourcePage });

function SourcePage() {
  return (
    <Shell>
      <div className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6">
        <SourceExplorer />
      </div>
    </Shell>
  );
}
