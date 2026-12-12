// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Engines: register locally installed UCI engines, define immutable profiles,
// and run the benchmark and determinism check as background jobs.

import { useCallback, useEffect, useRef, useState } from "react";

import { buildProfile, initialProfileForm, profileLabel, profileWarnings, shortHash } from "../engines/logic";
import type { ProfileForm } from "../engines/logic";
import { JobStrip } from "../foundry/JobStrip";
import { useJobs } from "../foundry/useJobs";
import { api } from "../services/api";
import { useSession } from "../services/session";
import type { Engine, EngineCandidate, EngineCheck, LimitType } from "../types/api";

function RegisterCard({ onRegistered }: { onRegistered: (engine: Engine) => void }) {
  const [candidates, setCandidates] = useState<EngineCandidate[]>([]);
  const [path, setPath] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    api
      .engineCandidates(controller.signal)
      .then(setCandidates)
      .catch(() => setCandidates([]));
    return () => controller.abort();
  }, []);

  const submit = () => {
    if (!path.trim()) {
      setError("Enter the path of the engine program.");
      return;
    }
    setBusy(true);
    setError(null);
    api
      .registerEngine(path.trim(), name.trim() || undefined)
      .then((res) => {
        setPath("");
        setName("");
        onRegistered(res.engine);
      })
      .catch((err: unknown) => setError((err as Error).message))
      .finally(() => setBusy(false));
  };

  return (
    <div className="card">
      <h2 className="card__title">Register an engine</h2>
      <p className="muted small">
        Chess MythLab never downloads engines. Install one yourself (for example{" "}
        <code className="mono">brew install stockfish</code>), then register the program by its path. Registration
        starts it once to read its name and options, and records the SHA-256 of the file.
      </p>
      {candidates.length ? (
        <ul className="candidates">
          {candidates.map((c) => (
            <li key={c.resolved}>
              <button type="button" className="button button--small" onClick={() => setPath(c.path)}>
                Use
              </button>
              <span className="mono small">{c.path}</span>
              <span className="muted small"> found via {c.source}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted small">No engine found in the usual install locations.</p>
      )}
      <div className="form-field">
        <label className="label" htmlFor="eng-path">
          Program path
        </label>
        <input
          id="eng-path"
          className="input mono"
          value={path}
          placeholder="/opt/homebrew/bin/stockfish"
          onChange={(e) => setPath(e.target.value)}
        />
      </div>
      <div className="form-field">
        <label className="label" htmlFor="eng-name">
          Display name (optional)
        </label>
        <input id="eng-name" className="input" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
      <button type="button" className="button button--primary" disabled={busy} onClick={submit}>
        {busy ? "Starting the engine…" : "Register"}
      </button>
    </div>
  );
}

function ProfileCreator({ engine, onCreated }: { engine: Engine; onCreated: () => void }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState<ProfileForm>(initialProfileForm);
  const [error, setError] = useState<string | null>(null);
  const set = (key: keyof ProfileForm) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  if (!open) {
    return (
      <button type="button" className="button button--small" onClick={() => setOpen(true)}>
        New profile…
      </button>
    );
  }
  const submit = () => {
    const built = buildProfile(form);
    if (!built.spec) {
      setError(built.error ?? "Invalid profile.");
      return;
    }
    api
      .createProfile(engine.id, built.spec)
      .then(() => {
        setOpen(false);
        setForm(initialProfileForm);
        setError(null);
        onCreated();
      })
      .catch((err: unknown) => setError((err as Error).message));
  };
  const id = (k: string) => `${engine.id}-${k}`;
  return (
    <div className="profile-form">
      <p className="muted small">Profiles are never edited. A different configuration is a new profile.</p>
      <div className="form-grid">
        <div className="form-field">
          <label className="label" htmlFor={id("name")}>
            Name
          </label>
          <input id={id("name")} className="input" value={form.name} onChange={set("name")} />
        </div>
        <div className="form-field">
          <label className="label" htmlFor={id("limit")}>
            Limit
          </label>
          <select
            id={id("limit")}
            className="input select"
            value={form.limitType}
            onChange={(e) => setForm((f) => ({ ...f, limitType: e.target.value as LimitType }))}
          >
            <option value="nodes">Nodes (reproducible)</option>
            <option value="depth">Depth</option>
            <option value="time">Time in ms (not reproducible)</option>
          </select>
        </div>
        <div className="form-field">
          <label className="label" htmlFor={id("value")}>
            {form.limitType === "nodes" ? "Nodes" : form.limitType === "depth" ? "Plies" : "Milliseconds"}
          </label>
          <input
            id={id("value")}
            className="input mono"
            inputMode="numeric"
            value={form.limitValue}
            onChange={set("limitValue")}
          />
        </div>
        <div className="form-field">
          <label className="label" htmlFor={id("threads")}>
            Threads
          </label>
          <input
            id={id("threads")}
            className="input mono"
            inputMode="numeric"
            value={form.threads}
            onChange={set("threads")}
          />
        </div>
        <div className="form-field">
          <label className="label" htmlFor={id("hash")}>
            Hash (MB)
          </label>
          <input
            id={id("hash")}
            className="input mono"
            inputMode="numeric"
            value={form.hashMb}
            onChange={set("hashMb")}
          />
        </div>
        <div className="form-field">
          <label className="label" htmlFor={id("multipv")}>
            Lines (MultiPV)
          </label>
          <input
            id={id("multipv")}
            className="input mono"
            inputMode="numeric"
            value={form.multipv}
            onChange={set("multipv")}
          />
        </div>
      </div>
      {profileWarnings(form).map((w) => (
        <p key={w} className="reason">
          {w}
        </p>
      ))}
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
      <div className="toolbar">
        <button type="button" className="button button--primary" onClick={submit}>
          Create profile
        </button>
        <button type="button" className="button button--quiet" onClick={() => setOpen(false)}>
          Cancel
        </button>
      </div>
    </div>
  );
}

interface BenchRow {
  name: string;
  nps: number | null;
  depth: number | null;
  best_move: string | null;
}
interface DeterminismRow {
  name: string;
  same_move_and_score: boolean;
  identical: boolean;
}

function CheckDetails({ check }: { check: EngineCheck }) {
  const r = check.result;
  if (check.kind === "bench") {
    const rows = (r.positions as BenchRow[] | undefined) ?? [];
    const seconds = (r.seconds_per_evaluation as Record<string, number | null> | undefined) ?? {};
    return (
      <>
        <p className="small">
          Seconds per evaluation on this machine:{" "}
          {Object.entries(seconds)
            .map(([nodes, s]) => `${Number(nodes).toLocaleString()} nodes ${s === null ? "n/a" : `${s} s`}`)
            .join(", ")}
          . Engine start-up {String(r.engine_start_ms)} ms.
        </p>
        <table className="table table--compact">
          <thead>
            <tr>
              <th scope="col">Position</th>
              <th scope="col">Nodes/s</th>
              <th scope="col">Depth</th>
              <th scope="col">Best move</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.name}>
                <td>{row.name}</td>
                <td className="mono">{row.nps?.toLocaleString() ?? "n/a"}</td>
                <td className="mono">{row.depth ?? "n/a"}</td>
                <td className="mono">{row.best_move ?? "n/a"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </>
    );
  }
  const rows = (r.positions as DeterminismRow[] | undefined) ?? [];
  return (
    <table className="table table--compact">
      <thead>
        <tr>
          <th scope="col">Position</th>
          <th scope="col">Same move and score</th>
          <th scope="col">Fully identical</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.name}>
            <td>{row.name}</td>
            <td>{row.same_move_and_score ? "yes" : "no"}</td>
            <td>{row.identical ? "yes" : "no"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function EngineLog({ engineId }: { engineId: string }) {
  const [lines, setLines] = useState<string[] | null>(null);
  const body = useRef<HTMLPreElement>(null);
  // The newest lines are at the end; show them first.
  useEffect(() => {
    if (body.current) body.current.scrollTop = body.current.scrollHeight;
  }, [lines]);
  return (
    <details
      className="log"
      onToggle={(e) => {
        if ((e.target as HTMLDetailsElement).open) {
          api
            .engineLog(engineId, 200)
            .then((res) => setLines(res.lines))
            .catch(() => setLines(["The log could not be loaded."]));
        }
      }}
    >
      <summary className="small">Engine log (last 200 lines)</summary>
      <pre ref={body} className="log__body mono">
        {lines === null ? "Loading…" : lines.join("\n") || "No log yet."}
      </pre>
    </details>
  );
}

function EngineCard({ engine, onChanged }: { engine: Engine; onChanged: () => void }) {
  const [detail, setDetail] = useState<Engine | null>(null);
  const [checkProfile, setCheckProfile] = useState(engine.profiles[0]?.id ?? "");
  const [error, setError] = useState<string | null>(null);
  const [confirmRetire, setConfirmRetire] = useState(false);

  const load = useCallback(() => {
    api
      .engine(engine.id)
      .then(setDetail)
      .catch((err: unknown) => setError((err as Error).message));
  }, [engine.id]);
  useEffect(load, [load, engine]);

  const queue = (kind: "bench" | "determinism") => {
    setError(null);
    api
      .queueEngineCheck(engine.id, { kind, profile_id: checkProfile || undefined })
      .then(onChanged)
      .catch((err: unknown) => setError((err as Error).message));
  };
  const profiles = detail?.profiles ?? engine.profiles;
  const checks = detail?.checks ?? [];
  return (
    <div className="card">
      <div className="card__head">
        <h2 className="card__title">{engine.display_name}</h2>
        {confirmRetire ? (
          <span className="toolbar">
            <button
              type="button"
              className="button button--small"
              onClick={() => {
                api
                  .retireEngine(engine.id)
                  .then(onChanged)
                  .catch((err: unknown) => setError((err as Error).message));
              }}
            >
              Confirm retire
            </button>
            <button
              type="button"
              className="button button--small button--quiet"
              onClick={() => setConfirmRetire(false)}
            >
              Keep
            </button>
          </span>
        ) : (
          <button type="button" className="button button--small button--quiet" onClick={() => setConfirmRetire(true)}>
            Retire…
          </button>
        )}
      </div>
      <dl className="facts">
        <dt>UCI name</dt>
        <dd>{engine.uci_id_name}</dd>
        <dt>Program</dt>
        <dd className="mono">{engine.binary_path ?? "n/a"}</dd>
        <dt>SHA-256</dt>
        <dd className="mono" title={engine.binary_sha256}>
          {shortHash(engine.binary_sha256)}…
        </dd>
        <dt>Options</dt>
        <dd>{detail?.options ? `${Object.keys(detail.options).length} reported by the engine` : "…"}</dd>
      </dl>
      {engine.last_error ? <p className="reason">Last error: {engine.last_error}</p> : null}
      {confirmRetire ? (
        <p className="muted small">Retiring hides the engine from use. Its profiles and check results are kept.</p>
      ) : null}

      <h3 className="stats__subtitle engine-section">Profiles</h3>
      <ul className="profiles">
        {profiles.map((p) => (
          <li key={p.id}>
            <span className={`badge ${p.reproducible ? "badge--available" : "badge--interrupted"}`}>
              {p.reproducible ? "reproducible" : "not reproducible"}
            </span>{" "}
            <strong>{p.name}</strong> <span className="muted small">{profileLabel(p)}</span>
          </li>
        ))}
      </ul>
      <ProfileCreator
        engine={engine}
        onCreated={() => {
          load();
          onChanged();
        }}
      />

      <h3 className="stats__subtitle engine-section">Checks</h3>
      <div className="toolbar">
        <label className="sr-only" htmlFor={`${engine.id}-check-profile`}>
          Profile for checks
        </label>
        <select
          id={`${engine.id}-check-profile`}
          className="input select select--inline"
          value={checkProfile}
          onChange={(e) => setCheckProfile(e.target.value)}
        >
          {profiles.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <button type="button" className="button" onClick={() => queue("bench")}>
          Run benchmark
        </button>
        <button type="button" className="button" onClick={() => queue("determinism")}>
          Check determinism
        </button>
      </div>
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
      {checks.length === 0 ? (
        <p className="muted small">
          No checks yet. The benchmark measures speed and memory on this machine; the determinism check verifies that a
          profile gives identical answers on repeated runs.
        </p>
      ) : (
        <ul className="checks">
          {checks.slice(0, 6).map((c) => (
            <li key={c.id}>
              <details>
                <summary>
                  <span
                    className={`badge ${c.passed === null ? "badge--completed" : c.passed ? "badge--available" : "badge--failed"}`}
                  >
                    {c.kind === "bench" ? "benchmark" : c.passed ? "passed" : "failed"}
                  </span>{" "}
                  <span className="small">{c.summary}</span>{" "}
                  <span className="muted small">
                    {profiles.find((p) => p.id === c.profile_id)?.name ?? c.profile_id}
                    {c.created_at ? `, ${new Date(c.created_at).toLocaleString()}` : ""}
                  </span>
                </summary>
                <CheckDetails check={c} />
              </details>
            </li>
          ))}
        </ul>
      )}
      <EngineLog engineId={engine.id} />
    </div>
  );
}

/** Public server: the engines and profiles published for visitors, read-only. */
function PublicEngines() {
  const { info, signedIn } = useSession();
  const [engines, setEngines] = useState<Engine[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    api
      .engines(controller.signal)
      .then(setEngines)
      .catch((err: unknown) => {
        if ((err as Error).name !== "AbortError") setError((err as Error).message);
      });
    return () => controller.abort();
  }, []);
  const limits = info?.limits;
  return (
    <div className="page page--narrow">
      <header className="page__header">
        <h1 className="page__title">Engines</h1>
      </header>
      <p className="lede">The engine installed on this server and the fixed profiles available for analysis.</p>
      {error ? (
        <div className="notice notice--error" role="alert">
          <p>{error}</p>
        </div>
      ) : null}
      {engines === null && !error ? <p className="muted">Loading…</p> : null}
      {engines?.length === 0 ? (
        <div className="card">
          <p className="muted">No engine is available on this server at the moment.</p>
        </div>
      ) : null}
      {engines?.map((engine) => (
        <div className="card" key={engine.id}>
          <h2 className="card__title">{engine.display_name}</h2>
          <dl className="facts">
            <dt>UCI name</dt>
            <dd>{engine.uci_id_name}</dd>
            <dt>Authors</dt>
            <dd>{engine.uci_id_author}</dd>
            <dt>SHA-256</dt>
            <dd className="mono" title={engine.binary_sha256}>
              {shortHash(engine.binary_sha256)}…
            </dd>
          </dl>
          <h3 className="stats__subtitle engine-section">Profiles</h3>
          <ul className="profiles">
            {engine.profiles.map((p) => (
              <li key={p.id}>
                <span className={`badge ${p.reproducible ? "badge--available" : "badge--interrupted"}`}>
                  {p.reproducible ? "reproducible" : "not reproducible"}
                </span>{" "}
                <strong>{p.name}</strong> <span className="muted small">{profileLabel(p)}</span>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {limits ? (
        <p className="muted small">
          {signedIn ? "Limits for signed-in accounts" : "Limits without an account"}: {limits.analyses_per_minute} analyses per minute and{" "}
          {limits.analyses_per_day} per day, up to {limits.analysis_max_lines} line
          {limits.analysis_max_lines === 1 ? "" : "s"} each. Analyse positions from the{" "}
          <a href="#/explorer">Explorer</a>.{signedIn ? "" : " Signing in raises these limits."}
        </p>
      ) : null}
      <p className="muted small">
        Stockfish is free software under the GNU General Public License version 3, installed and run as a separate
        program by the server administrator.
      </p>
    </div>
  );
}

export function EnginesPage() {
  const { isPublic } = useSession();
  return isPublic ? <PublicEngines /> : <LocalEngines />;
}

function LocalEngines() {
  const [engines, setEngines] = useState<Engine[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    api
      .engines()
      .then((list) => {
        setEngines(list);
        setError(null);
      })
      .catch((err: unknown) => setError((err as Error).message));
  }, []);
  const [jobs, setJobs] = useJobs(refresh);
  useEffect(refresh, [refresh]);

  const afterChange = () => {
    refresh();
    api
      .jobs()
      .then(setJobs)
      .catch(() => undefined);
  };
  const jobAction = (action: (id: string) => Promise<unknown>) => (id: string) => {
    action(id)
      .then(afterChange)
      .catch((err: unknown) => setError((err as Error).message));
  };

  return (
    <div className="page page--wide">
      <header className="page__header">
        <h1 className="page__title">Engines</h1>
      </header>
      <p className="lede">
        Local UCI engines, their fixed profiles, and checks of speed and determinism on this machine.
      </p>
      {error ? (
        <div className="notice notice--error" role="alert">
          <p>{error}</p>
        </div>
      ) : null}
      <JobStrip data={jobs} datasetNames={{}} onCancel={jobAction(api.cancelJob)} onResume={jobAction(api.resumeJob)} />
      <div className="foundry">
        <div className="foundry__side">
          <RegisterCard onRegistered={afterChange} />
        </div>
        <div className="foundry__main">
          {engines === null ? <p className="muted">Loading…</p> : null}
          {engines?.length === 0 ? (
            <div className="card">
              <p className="muted">No engine registered yet. Engine features stay off until one is.</p>
            </div>
          ) : null}
          {engines?.map((e) => (
            <EngineCard key={e.id} engine={e} onChanged={afterChange} />
          ))}
        </div>
      </div>
    </div>
  );
}
