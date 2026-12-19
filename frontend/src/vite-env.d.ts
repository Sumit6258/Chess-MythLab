// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** "local" (the research lab, with the FastAPI backend) or "static" (the public site). Set by vite.config.ts. */
  readonly VITE_APP_MODE?: string;
  /**
   * Local mode only. In the dev server it is where /api is forwarded (default
   * http://127.0.0.1:8000). In a built local bundle served from another origin,
   * requests go to it directly. Never set for static builds.
   */
  readonly VITE_API_BASE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
