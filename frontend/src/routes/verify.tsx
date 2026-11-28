import { createFileRoute } from "@tanstack/react-router";
import { Shell } from "@/components/Shell";
import { VerifyReport } from "@/components/VerifyReport";

export const Route = createFileRoute("/verify")({ component: VerifyPage });

function VerifyPage() {
  return (
    <Shell>
      <div className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6">
        <VerifyReport />
      </div>
    </Shell>
  );
}
