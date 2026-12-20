// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Live hardware, storage and tool report from `GET /api/system/diagnostics`.

import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "../services/api";
import { useSession } from "../services/session";
import type { Diagnostics } from "../types/api";

export function formatBytes(value: number | null | undefined): string {
  if (value === null || value === undefined) return "n/a";
  const gb = value / 1024 ** 3;
  if (gb >= 1) return `${gb.toFixed(2)} GB`;
  return `${(value / 1024 ** 2).toFixed(0)} MB`;
}

export function SystemPage() {
  const { isPublic } = useSession();
  return isPublic ? (
    <div className="page page--narrow">
      <h1 className="page__title">System</h1>
      <p className="muted">Machine diagnostics are available only in a local installation.</p>
    </div>
  ) : (
    <LocalSystem />
  );
}

function LocalSystem() {
  const [report, setReport] = useState<Diagnostics | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback((signal?: AbortSignal) => {
    setError(null);
    api
      .diagnostics(signal)
      .then(setReport)
      .catch((err: unknown) => {
        if ((err as Error).name === "AbortError") return;
        setError(err instanceof ApiError ? err.message : String(err));
      });
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    return () => controller.abort();
  }, [load]);

  if (error) return <div className="notice notice--error" role="alert">{error}</div>;
  if (!report) return <p className="muted">Measuring the system…</p>;

  const r = report;
  const rows: [string, string][] = [
    ["Operating system", `${r.system.name} ${r.system.version} (${r.system.architecture})${r.system.rosetta_translated ? ", Rosetta" : ""}`],
    ["Python", `${r.python.version}${r.python.virtualenv_active ? " (virtual environment)" : ""}`],
    ["CPU", `${r.cpu.model}, ${r.cpu.logical_cores ?? "?"} logical / ${r.cpu.physical_cores ?? "?"} physical cores`],
    ["Memory", `${formatBytes(r.memory.available_bytes)} available of ${formatBytes(r.memory.total_bytes)}`],
    ["Internal storage", `${formatBytes(r.internal_storage.free_bytes)} free of ${formatBytes(r.internal_storage.total_bytes)}`],
    ["Data directory", `${r.data_dir.path ?? "not set"} (${r.data_dir.state})`],
    ["External free space", formatBytes(r.data_dir.free_bytes)],
    ["PyTorch", r.pytorch.installed ? `${r.pytorch.version}` : "not installed"],
    [
      "Stockfish",
      r.stockfish.starts
        ? `${r.stockfish.id_name} (Threads ${r.stockfish.threads}, Hash ${r.stockfish.hash_mb} MB)`
        : `not configured (defaults: Threads ${r.stockfish.threads}, Hash ${r.stockfish.hash_mb} MB)`,
    ],
  ];
  if (r.sizes) {
    rows.push(
      ["Python environment", formatBytes(r.sizes.venv_bytes)],
      ["node_modules", formatBytes(r.sizes.node_modules_bytes)],
      ["Metadata database", formatBytes(r.sizes.database_bytes)],
    );
  }

  return (
    <div className="page">
      <header className="page__header">
        <h1 className="page__title">System</h1>
        <button type="button" className="button" onClick={() => load()}>
          Measure again
        </button>
      </header>
      <div className="card">
        <h2 className="card__title">Verdict</h2>
        {r.verdict.length === 0 ? (
          <p>No issues found.</p>
        ) : (
          <ul className="verdict">
            {r.verdict.map((finding) => (
              <li key={finding.message} className={`verdict__item verdict__item--${finding.level}`}>
                <span className="verdict__level">{finding.level.charAt(0).toUpperCase() + finding.level.slice(1)}:</span> {finding.message}
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="card">
        <h2 className="card__title">Measurements</h2>
        <table className="table">
          <tbody>
            {rows.map(([label, value]) => (
              <tr key={label}>
                <th scope="row">{label}</th>
                <td className="mono">{value}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="muted small">{r.data_dir.message}</p>
      </div>
    </div>
  );
}
