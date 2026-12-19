// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

import { resolveBuildConfig } from "./src/build-mode";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  const build = resolveBuildConfig(mode, env, process.env);
  // Make the resolved mode visible to the app as import.meta.env.VITE_APP_MODE,
  // including when it was chosen by --mode static or by Cloudflare Pages.
  process.env.VITE_APP_MODE = build.appMode;
  if (mode !== "test") console.info(`Chess MythLab: ${build.appMode} mode (${build.reason})`);

  return {
    plugins: [react()],
    server: {
      host: "127.0.0.1",
      port: 5173,
      // Local mode: the browser calls /api on this origin and Vite forwards it to
      // the API, so the page and the API never need cross-origin requests.
      proxy: build.proxyTarget ? { "/api": build.proxyTarget } : undefined,
    },
    build: { outDir: "dist", sourcemap: false },
    test: {
      environment: "jsdom",
      include: ["src/**/*.test.{ts,tsx}"],
    },
  };
});
