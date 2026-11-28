import { useEffect } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { Shell } from "@/components/Shell";

export const Route = createFileRoute("/models")({ component: ModelsRedirect });

/**
 * 旧入口兼容：模型配置已并入右上角「设置 · 模型接入」。
 * 保留 /models 路径，直接跳到设置弹窗对应 tab，避免旧书签 404。
 */
function ModelsRedirect() {
  useEffect(() => {
    window.location.replace("/#settings/models");
  }, []);
  return (
    <Shell>
      <div className="mx-auto w-full max-w-7xl px-4 py-10 sm:px-6">
        <p className="hairline bg-card p-6 text-center font-mono text-xs text-muted-foreground">
          模型配置已移入右上角设置，正在跳转…
        </p>
      </div>
    </Shell>
  );
}
