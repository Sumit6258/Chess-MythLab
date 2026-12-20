// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The colour theme: dark (default) or light, kept on <html data-theme> and in
// localStorage. public/theme-boot.js applies the saved choice before the first
// paint; this module changes it while the app runs and keeps tabs in step.

import { useEffect, useState } from "react";

export type Theme = "dark" | "light";
export const THEME_KEY = "chess-mythlab-theme";
const EVENT = "chess-mythlab-theme";

export function currentTheme(): Theme {
  return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
}

export function applyTheme(theme: Theme): void {
  const root = document.documentElement;
  if (theme === "light") root.setAttribute("data-theme", "light");
  else root.removeAttribute("data-theme");
  try {
    if (theme === "light") window.localStorage.setItem(THEME_KEY, "light");
    else window.localStorage.removeItem(THEME_KEY);
  } catch {
    // Storage blocked: the theme still applies until the page is reloaded.
  }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: theme }));
}

/** The theme and a setter; follows changes made elsewhere on the page or in another tab. */
export function useTheme(): [Theme, (theme: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(currentTheme);
  useEffect(() => {
    const sync = () => setTheme(currentTheme());
    const onStorage = (event: StorageEvent) => {
      if (event.key !== THEME_KEY) return;
      const next: Theme = event.newValue === "light" ? "light" : "dark";
      if (next !== currentTheme()) applyTheme(next);
      sync();
    };
    window.addEventListener(EVENT, sync);
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener(EVENT, sync);
      window.removeEventListener("storage", onStorage);
    };
  }, []);
  return [theme, applyTheme];
}
