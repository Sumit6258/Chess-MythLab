// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Which application a build produces, decided once when Vite starts.
//
// local   The research lab: every page talks to the FastAPI backend. The dev
//         server forwards /api to VITE_API_BASE (default http://127.0.0.1:8000),
//         so the browser stays on one origin and needs no CORS.
// static  The public site on Cloudflare Pages: no backend at all. Board rules
//         run in the browser and research appears as published static files.
//
// The rules below refuse ambiguous builds instead of guessing, because a public
// build that quietly falls back to "/api" on its own origin is exactly the
// failure this separation fixes.

export type AppMode = "local" | "static";

export const DEFAULT_LOCAL_API = "http://127.0.0.1:8000";

export interface BuildEnv {
  VITE_APP_MODE?: string;
  VITE_API_BASE?: string;
}

export interface BuildConfig {
  appMode: AppMode;
  /** Where the dev server forwards /api in local mode; null in static mode. */
  proxyTarget: string | null;
  /** Why this mode was chosen, printed when Vite starts. */
  reason: string;
}

export class BuildModeError extends Error {
  constructor(message: string) {
    super(`Chess MythLab build configuration: ${message}`);
    this.name = "BuildModeError";
  }
}

/**
 * @param viteMode  Vite's --mode ("development", "production", "test" or "static").
 * @param env       VITE_ variables from .env files and the environment.
 * @param ciEnv     The process environment; only CF_PAGES is read.
 */
export function resolveBuildConfig(viteMode: string, env: BuildEnv, ciEnv: { CF_PAGES?: string }): BuildConfig {
  const requested = (env.VITE_APP_MODE ?? "").trim();
  const apiBase = (env.VITE_API_BASE ?? "").trim();
  const onPages = ciEnv.CF_PAGES === "1";

  if (requested && requested !== "local" && requested !== "static") {
    throw new BuildModeError(`VITE_APP_MODE must be "local" or "static", not "${requested}".`);
  }
  if (viteMode === "static" && requested === "local") {
    throw new BuildModeError('"--mode static" conflicts with VITE_APP_MODE=local.');
  }
  if (onPages && requested === "local") {
    throw new BuildModeError(
      "Cloudflare Pages (CF_PAGES=1) hosts the static site; VITE_APP_MODE=local would make it call a backend that does not exist.",
    );
  }

  let appMode: AppMode;
  let reason: string;
  if (requested) {
    appMode = requested as AppMode;
    reason = `VITE_APP_MODE=${requested}`;
  } else if (viteMode === "static") {
    appMode = "static";
    reason = "--mode static";
  } else if (onPages) {
    appMode = "static";
    reason = "Cloudflare Pages build (CF_PAGES=1)";
  } else {
    appMode = "local";
    reason = "default for development and local builds";
  }

  if (appMode === "static") {
    if (apiBase) {
      throw new BuildModeError(
        `VITE_API_BASE is set (${apiBase}) for a static build. The public site has no backend; remove the variable.`,
      );
    }
    return { appMode, proxyTarget: null, reason };
  }
  if (apiBase && !/^https?:\/\/[^/\s]+$/.test(apiBase.replace(/\/+$/, ""))) {
    throw new BuildModeError(`VITE_API_BASE must be an origin such as ${DEFAULT_LOCAL_API}, not "${apiBase}".`);
  }
  return { appMode, proxyTarget: (apiBase || DEFAULT_LOCAL_API).replace(/\/+$/, ""), reason };
}
