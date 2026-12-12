// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Ownership metadata checks: every source file carries the header, and the
// HTML entry point names the author.

// @vitest-environment node
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const ROOT = join(__dirname, "..");
const HEADER = "Copyright © 2026 Sumit Suman. All rights reserved.";

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) return sourceFiles(full);
    return /\.(ts|tsx|css)$/.test(name) ? [full] : [];
  });
}

describe("provenance", () => {
  it.each(sourceFiles(join(ROOT, "src")))("%s has the copyright header", (file) => {
    const head = readFileSync(file, "utf8").split("\n").slice(0, 3).join("\n");
    expect(head).toContain(HEADER);
  });

  it("index.html carries author and copyright metadata", () => {
    const html = readFileSync(join(ROOT, "index.html"), "utf8");
    expect(html).toContain('<meta name="author" content="Sumit Suman" />');
    expect(html).toContain(HEADER);
  });

  it("package.json names the author and makes no licence grant", () => {
    const pkg = JSON.parse(readFileSync(join(ROOT, "package.json"), "utf8")) as Record<string, unknown>;
    expect(pkg.author).toBe("Sumit Suman");
    expect(pkg.license).toBe("UNLICENSED");
    expect(pkg.private).toBe(true);
  });
});
