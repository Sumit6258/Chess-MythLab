// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The application mode at run time (resolved at build time by vite.config.ts).
//
// Read on every call rather than once at import, so tests can switch modes
// with vi.stubEnv without reloading modules.

import type { AppMode } from "../build-mode";

export function appMode(): AppMode {
  return import.meta.env.VITE_APP_MODE === "static" ? "static" : "local";
}

/** True for the public static site, which has no backend. */
export function isStatic(): boolean {
  return appMode() === "static";
}

/**
 * The origin API requests go to, or "" for the page's own origin.
 *
 * The dev server forwards /api itself, so requests stay relative there. A
 * built local bundle uses VITE_API_BASE when it is served away from the API;
 * otherwise (the backend serving the built app) requests are same-origin.
 * Static builds never send API requests, so this is never used there.
 */
export function apiBase(): string {
  if (isStatic() || import.meta.env.DEV) return "";
  return (import.meta.env.VITE_API_BASE ?? "").replace(/\/+$/, "");
}
