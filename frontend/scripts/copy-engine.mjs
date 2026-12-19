// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Copy the Stockfish WebAssembly engine into public/engine/ for the dev server
// and the builds, with its licence and a notice saying where its source is.
//
// The engine comes from the pinned npm package "stockfish" (GPL-3.0). Every
// file is checked against the SHA-256 recorded in engine/engine.json, so the
// site only ever serves the exact build whose source the notice names. Any
// mismatch stops the build. Nothing is downloaded here: npm installs the
// package like any other dependency.

import { createHash } from "node:crypto";
import { copyFileSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const manifest = JSON.parse(readFileSync(join(root, "engine", "engine.json"), "utf-8"));
const packageDir = join(root, "node_modules", manifest.package);
const outDir = join(root, "public", "engine");

const installed = JSON.parse(readFileSync(join(packageDir, "package.json"), "utf-8")).version;
if (installed !== manifest.version) {
  console.error(`copy-engine: node_modules has ${manifest.package} ${installed}, engine.json pins ${manifest.version}. Run npm ci.`);
  process.exit(1);
}

const sha256 = (path) => createHash("sha256").update(readFileSync(path)).digest("hex");

rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });
for (const [name, file] of Object.entries(manifest.files)) {
  const source = join(packageDir, file.from);
  const actual = sha256(source);
  if (actual !== file.sha256) {
    console.error(`copy-engine: ${file.from} has SHA-256 ${actual}, expected ${file.sha256}. Refusing to copy it.`);
    process.exit(1);
  }
  copyFileSync(source, join(outDir, name));
}

const { source } = manifest;
const notice = readFileSync(join(root, "engine", "NOTICE.txt"), "utf-8")
  .replaceAll("{{version}}", manifest.version)
  .replaceAll("{{network}}", manifest.network)
  .replaceAll("{{repository}}", source.repository)
  .replaceAll("{{tag}}", source.tag)
  .replaceAll("{{commit}}", source.commit)
  .replaceAll("{{mirror}}", source.mirror ? `    Mirror      ${source.mirror}\n` : "")
  .replaceAll("{{network_urls}}", source.network_urls.map((url) => `    ${url}`).join("\n"))
  .replaceAll(
    "{{hashes}}",
    Object.entries(manifest.files)
      .map(([name, file]) => `  ${file.sha256}  ${name}`)
      .join("\n"),
  );
writeFileSync(join(outDir, "NOTICE.txt"), notice);
console.info(`copy-engine: Stockfish.js ${manifest.version} copied to public/engine/ with its licence and source notice`);
