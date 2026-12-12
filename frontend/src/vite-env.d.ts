// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Origin of the API for a deployed build, e.g. https://api.chess.sumitsuman.com. Empty: same origin. */
  readonly VITE_API_BASE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
