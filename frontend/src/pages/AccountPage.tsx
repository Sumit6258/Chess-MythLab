// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Account page (public server): usage against limits, uploaded files, sign-out
// and account deletion.

import { useCallback, useEffect, useState } from "react";

import { formatBytes } from "../foundry/logic";
import { ApiError, api } from "../services/api";
import { useSession } from "../services/session";
import type { AccountInfo } from "../types/api";

export const SIGN_IN_NOTICES: Record<string, string> = {
  failed: "Sign-in did not complete. Start again; it must finish in the same browser within ten minutes.",
  cancelled: "Sign-in was cancelled on GitHub.",
  unavailable: "Sign-in is not available on this server at the moment.",
};

function formatDate(iso: string | null | undefined): string {
  return iso ? new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" }) : "";
}

function Meter({ label, used, limit, bytes = false }: { label: string; used: number; limit: number; bytes?: boolean }) {
  const show = (v: number) => (bytes ? formatBytes(v) : v.toLocaleString());
  return (
    <>
      <dt>{label}</dt>
      <dd className="mono">
        {show(used)} of {show(limit)}
      </dd>
    </>
  );
}

function DeleteAccount({ login, days, onDone }: { login: string; days: number; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);
  if (!open) {
    return (
      <button type="button" className="button button--quiet" onClick={() => setOpen(true)}>
        Delete my account…
      </button>
    );
  }
  return (
    <div className="remove">
      <p className="small">
        The account is signed out on every device at once. Its datasets, uploaded files and job history are hidden
        immediately and deleted permanently after {days} days; signing in again before then allows cancelling. Type{" "}
        <strong className="mono">{login}</strong> to confirm.
      </p>
      <div className="field-row">
        <label className="sr-only" htmlFor="confirm-delete">
          GitHub login
        </label>
        <input id="confirm-delete" className="input mono" value={typed} onChange={(e) => setTyped(e.target.value)} />
        <button
          type="button"
          className="button"
          disabled={typed !== login}
          onClick={() => {
            api
              .deleteAccount(typed)
              .then(onDone)
              .catch((err: unknown) => setError((err as Error).message));
          }}
        >
          Delete account
        </button>
        <button type="button" className="button button--quiet" onClick={() => setOpen(false)}>
          Keep
        </button>
      </div>
      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export function AccountPage({ notice }: { notice: string | null }) {
  const session = useSession();
  const [account, setAccount] = useState<AccountInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deleted, setDeleted] = useState(false);

  const load = useCallback(() => {
    if (!session.signedIn) return;
    api
      .account()
      .then(setAccount)
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : String(err)));
  }, [session.signedIn]);
  useEffect(load, [load]);

  const banner = notice && SIGN_IN_NOTICES[notice] ? <div className="notice">{SIGN_IN_NOTICES[notice]}</div> : null;

  if (!session.isPublic) {
    return (
      <div className="page page--narrow">
        <h1 className="page__title">Account</h1>
        <p className="muted">This is a local installation. Accounts exist only on the public server.</p>
      </div>
    );
  }
  if (deleted) {
    return (
      <div className="page page--narrow">
        <h1 className="page__title">Account deletion requested</h1>
        <div className="card prose">
          <p>
            The account has been signed out. Its data is hidden now and will be deleted permanently after{" "}
            {session.info?.privacy?.deletion_grace_days ?? 7} days.
          </p>
        </div>
      </div>
    );
  }
  if (!session.signedIn || !session.info?.user) {
    return (
      <div className="page page--narrow">
        <h1 className="page__title">Account</h1>
        {banner}
        <div className="card prose">
          <p>
            Exploring the board, browsing curated datasets and running small engine analyses work without an account.
            Signing in with GitHub adds a private workspace: personal datasets, PGN uploads and job history.
          </p>
          <p className="muted small">
            Only the GitHub user number and login name are stored. See the <a href="#/privacy">privacy notice</a>.
          </p>
          {session.info?.sign_in_available ? (
            <a className="button button--primary" href={api.signInUrl("/#/account")}>
              Sign in with GitHub
            </a>
          ) : (
            <p className="muted">Sign-in is not available on this server at the moment.</p>
          )}
        </div>
      </div>
    );
  }

  const user = account?.user ?? session.info.user;
  const days = session.info.privacy?.deletion_grace_days ?? 7;
  return (
    <div className="page page--narrow">
      <header className="page__header">
        <h1 className="page__title">{user.login}</h1>
        <button
          type="button"
          className="button button--quiet"
          onClick={() => {
            api
              .signOut()
              .then(session.refresh)
              .catch((err: unknown) => setError((err as Error).message));
          }}
        >
          Sign out
        </button>
      </header>
      {banner}
      {error ? (
        <div className="notice notice--error" role="alert">
          <p>{error}</p>
        </div>
      ) : null}
      {user.status === "pending_deletion" ? (
        <div className="notice" role="status">
          <p>
            This account is scheduled for permanent deletion on {formatDate(user.permanent_deletion_at)}.
          </p>
          <button
            type="button"
            className="button"
            onClick={() => {
              api
                .cancelAccountDeletion()
                .then(() => {
                  session.refresh();
                  load();
                })
                .catch((err: unknown) => setError((err as Error).message));
            }}
          >
            Cancel deletion
          </button>
        </div>
      ) : null}
      {account ? (
        <div className="card">
          <h2 className="card__title">Usage</h2>
          <dl className="facts">
            <Meter label="Datasets" used={account.usage.datasets} limit={account.limits.datasets} />
            <Meter label="Storage" used={account.usage.storage_bytes} limit={account.limits.storage_bytes} bytes />
            <Meter label="Analyses today" used={account.usage.analyses_today} limit={account.limits.analyses_per_day} />
            <Meter label="Job runs today" used={account.usage.job_runs_today} limit={account.limits.job_runs_per_day} />
          </dl>
          <p className="muted small">
            Up to {account.limits.positions_per_dataset.toLocaleString()} positions per dataset, uploads up to{" "}
            {formatBytes(account.limits.upload_bytes)}, analyses up to {account.limits.analysis_max_nodes.toLocaleString()}{" "}
            nodes and {account.limits.analysis_max_lines} lines, jobs up to {account.limits.job_max_minutes} minutes per
            run. Daily counts reset at midnight UTC.
          </p>
        </div>
      ) : null}
      {account ? (
        <div className="card">
          <h2 className="card__title">Uploaded files</h2>
          {account.uploads.length === 0 ? (
            <p className="muted small">No uploads. PGN files are uploaded when a dataset is created from a PGN file.</p>
          ) : (
            <ul className="uploads">
              {account.uploads.map((u) => (
                <li key={u.id} className="toolbar">
                  <span className="mono small">{u.filename}</span>
                  <span className="muted small">{formatBytes(u.size_bytes)}</span>
                  <span className="toolbar__spacer" />
                  <button
                    type="button"
                    className="button button--small button--quiet"
                    onClick={() => {
                      api
                        .removeUpload(u.id)
                        .then(load)
                        .catch((err: unknown) => setError((err as Error).message));
                    }}
                  >
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          )}
          <p className="muted small">Removed files are deleted permanently after {days} days.</p>
        </div>
      ) : null}
      {user.status === "active" ? (
        <div className="card">
          <h2 className="card__title">Delete account</h2>
          <DeleteAccount
            login={user.login}
            days={days}
            onDone={() => {
              setDeleted(true);
              session.refresh();
            }}
          />
        </div>
      ) : null}
    </div>
  );
}
