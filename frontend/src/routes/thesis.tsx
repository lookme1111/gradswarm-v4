import { createFileRoute } from "@tanstack/react-router";
import { Shell } from "@/components/Shell";
import { ThesisReader } from "@/components/ThesisReader";

export const Route = createFileRoute("/thesis")({ component: ThesisPage });

function ThesisPage() {
  return (
    <Shell>
      <div className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6">
        <ThesisReader />
      </div>
    </Shell>
  );
}
