// 根布局：Provider 放这里；页面路由在 src/routes/ 下单独建文件，勿堆进 index.tsx
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider } from 'next-themes';
import {
  Outlet,
  Navigate,
  createRootRouteWithContext,
  useRouterState,
} from '@tanstack/react-router';
import { Toaster } from '@/components/ui/sonner';
import { RunProvider } from '@/lib/store';

function NotFoundComponent() {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  if (pathname === '/') return null;
  return <Navigate to="/" replace />;
}

function ErrorComponent({ error, reset }: { error: unknown; reset: () => void }) {
  console.error(error);
  // 以前是一律 redirect 回首页，出错被静默吞掉；改成显式报错，方便定位也避免误以为“页面就是长这样”。
  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-16">
      <div className="hairline bg-card p-6">
        <p className="label-tag mb-2">page error · 页面渲染失败</p>
        <p className="font-mono text-sm text-destructive break-all">
          {error instanceof Error ? error.message : String(error)}
        </p>
        <div className="mt-4 flex gap-2">
          <button type="button" onClick={reset}
            className="border border-border px-3 py-1.5 font-mono text-xs text-muted-foreground hover:text-foreground">
            重试
          </button>
          <a href="/" className="border border-border px-3 py-1.5 font-mono text-xs text-muted-foreground hover:text-foreground">
            回首页
          </a>
        </div>
      </div>
    </div>
  );
}

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  component: RootComponent,
  notFoundComponent: NotFoundComponent,
  errorComponent: ErrorComponent,
});

function RootComponent() {
  const { queryClient } = Route.useRouteContext();

  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider attribute="class" forcedTheme="dark" storageKey="meoo-theme">
        <RunProvider>
          <Outlet />
        </RunProvider>
        <Toaster />
      </ThemeProvider>
    </QueryClientProvider>
  );
}
