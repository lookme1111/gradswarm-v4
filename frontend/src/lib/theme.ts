// 主题：data-theme 写在 <html> 上，CSS token 在 styles.css 里整体切换。
export type Theme = "dark" | "light";

const KEY = "gradswarm.theme";

export function getTheme(): Theme {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    /* localStorage 被禁用时静默降级 */
  }
  return "dark";
}

export function applyTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    /* ignore */
  }
}

export function initTheme(): Theme {
  // 支持 ?theme=light 强制主题（截图/演示用），否则读本地偏好
  let theme: Theme = getTheme();
  try {
    const q = new URLSearchParams(window.location.search).get("theme");
    if (q === "light" || q === "dark") theme = q;
  } catch {
    /* ignore */
  }
  document.documentElement.dataset.theme = theme;
  return theme;
}
