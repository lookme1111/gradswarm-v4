import { createFileRoute } from "@tanstack/react-router";
import { Shell } from "@/components/Shell";
import { WizardPanel } from "@/components/WizardPanel";

export const Route = createFileRoute("/wizard")({ component: WizardPage });

function WizardPage() {
  return (
    <Shell>
      <div className="mx-auto w-full max-w-4xl px-4 py-6 sm:px-6">
        <WizardPanel />
      </div>
    </Shell>
  );
}
