# AGENTS.md

## Architecture
- 单一事实源：`src/types/index.ts` 冻结 project.json 字段名；`src/lib/engine.ts` 用种子化 PRNG 生成完整事实源（design.* / thesis.* / meta / repro）。
- 编排：`src/lib/store.tsx` 的 RunProvider 驱动 9 agent + 8 闸门 + 自动返工（最多 2 轮），localStorage 持久化运行结果与配置。
- 核验：`src/lib/verify.ts` 负责 claim 逐条溯源、占位拦截、Crossref 存在性核验（不可达降级待核验）、md/tex 导出。
- 轨道隔离：组件经 `useRun()` 只读事实源；论文轨不写 design.*，失败时指标留空标 TODO-待填、论文轨不放行。

## Lessons
- Web 端仅实现 mock 档；live 模型、真实子进程、xelatex 排版未接入，UI 必须显式标注边界，不得伪装真实能力。
- useEffect 的依赖数组在渲染期求值：若引用其后才声明的 useCallback（如 startRun）会触发 TDZ ReferenceError 白屏；autorun 等 effect 必须放在被引用回调定义之后。
- 可复现深链 `?autorun=1`（可叠加 `?fail=1`）挂载即驱动 RunProvider 运行，用于截图/回归取证；演示节奏 PIPELINE durationMs 需控制在截图 settle 上限内才能捕获完成态。
- 同 seed 的 mock 输出需字节级稳定（时间戳例外），保证可复现；注入失败开关用于演示 g5 拦截与「失败不编数」。
- Shell 状态条换行会改变导航实际高度：--shell-header-h 由 Shell 用 ResizeObserver 实测写回；页内常驻条与锚点偏移必须消费该 token，硬编码估值会在移动端换行时露缝。
- #hash 深链首载不自动滚动（路由未启用 scrollRestoration），滚动态验收不能靠深链截图；scroll-spy 需「页顶恒定首项 + 顶边越线回算」兜底，纯交叉事件顺序在高视口下会高亮漂移。
