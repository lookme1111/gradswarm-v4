import type { ReactNode } from "react";

export function EmptyState({ icon, title, description, action }: {
  icon: ReactNode;
  title: string;
  description: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="hairline bg-card flex flex-col items-center justify-center gap-4 px-6 py-20 text-center">
      <div className="text-muted-foreground">{icon}</div>
      <div className="max-w-md">
        <h2 className="font-display text-lg font-semibold text-foreground">{title}</h2>
        <p className="mt-1.5 text-sm text-muted-foreground">{description}</p>
      </div>
      {action}
    </div>
  );
}