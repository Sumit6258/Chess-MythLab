// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Privacy notice for the public server. The retention periods shown come from
// the server's own configuration, so the notice always matches what it does.

import { useSession } from "../services/session";

/** The public static site: no server, so nothing is collected by Chess MythLab itself. */
function StaticPrivacy() {
  return (
    <div className="page page--narrow">
      <h1 className="page__title">Privacy</h1>
      <p className="lede">What this site stores, and what stays in the browser.</p>
      <div className="card prose">
        <p>
          This public site is a set of static files with no Chess MythLab server behind it. There are no accounts, no
          cookies set by Chess MythLab, no tracking and no third-party analytics.
        </p>
        <p>
          Positions and games loaded on the analysis board are processed in the browser and are not sent anywhere.
          Published research reports are read from files on this site.
        </p>
        <p>
          A few things are kept in this browser&apos;s own storage and never leave it: the colour theme, if the light
          theme is chosen, a practice game in progress, so a reload continues it, the puzzle level and motif, and
          learning progress (puzzle attempts, practice results and reviewed games with their moves), and progress in the
          Learn course (finished lessons, their stars and dates). Progress leaves the browser only as a file, when it is
          exported by hand. Clearing the site&apos;s data in the browser removes them. Puzzles are read from files on
          this site; the links to a puzzle or its game on lichess.org open Lichess only when followed.
        </p>
        <p>
          Loading a game from Chess.com and opening a game link on the analysis board are the exceptions, and run only
          when used. For Chess.com the browser asks the Published-Data API (api.chess.com) for the named player&apos;s
          games; for a Lichess link it asks lichess.org for that one game. No cookies or referrer are sent. The site
          asked receives the request, including the network address, under its own privacy policy. The game is loaded in
          the browser only, and is remembered there only if it is reviewed.
        </p>
        <p>
          Cloudflare delivers the site and processes network addresses and other technical request data as part of doing
          so, under its own privacy policy.
        </p>
      </div>
    </div>
  );
}

export function PrivacyPage() {
  const { info, isStatic } = useSession();
  if (isStatic) return <StaticPrivacy />;
  const grace = info?.privacy?.deletion_grace_days ?? 7;
  const backups = info?.privacy?.backup_retention_days ?? 30;
  const sessionDays = info?.privacy?.session_days ?? 14;
  return (
    <div className="page page--narrow">
      <h1 className="page__title">Privacy</h1>
      <p className="lede">What Chess MythLab stores, why, and for how long.</p>
      <div className="card prose">
        <h2 className="card__title">Without an account</h2>
        <p>
          Chess MythLab adds no tracking and no third-party analytics. To enforce fair-use limits, the server counts
          requests per network address. Addresses are stored only as salted one-way hashes, and the counters are
          discarded after a few days. Cloudflare, which delivers the site and carries its traffic, processes network
          addresses as part of doing so.
        </p>
        <p>
          The colour theme, if the light theme is chosen, a practice game in progress, learning progress and progress in
          the Learn course are kept in the browser&apos;s own storage and are not sent to the server. Loading a game
          from Chess.com or opening a Lichess or Chess.com game link asks that site for the game from the browser,
          without cookies, and only when used.
        </p>
        <h2 className="card__title">With a GitHub account</h2>
        <p>
          Signing in stores the GitHub user number and login name, and the time of signing in. No email address, no
          GitHub access token and no other profile data is kept. Sign-in sets one cookie, which holds a random session
          identifier, is sent only to the Chess MythLab API and expires after {sessionDays} days without use.
        </p>
        <p>
          Content created while signed in (datasets, uploaded PGN files, job history) is private to that account.
          Curated public datasets are visible to everyone.
        </p>
        <h2 className="card__title">Deletion</h2>
        <p>
          Removing a dataset or an uploaded file, or deleting an account, hides it immediately. It is then deleted
          permanently from the live service after {grace} days. Deleting an account signs it out everywhere at once;
          signing in again within those {grace} days allows cancelling.
        </p>
        <p>
          For disaster recovery the server keeps backups, encrypted at rest, for up to {backups} days. Deleted data can
          remain in a backup until that backup expires, so it is gone from all copies at most {grace + backups} days
          after the request. Every deletion is recorded in a deletion ledger, which is applied again whenever a backup
          is restored, so deleted data is never brought back into service.
        </p>
        <h2 className="card__title">Engine analyses</h2>
        <p>
          Positions submitted for analysis are sent to the server, analysed and returned. They are not stored, except in
          short technical logs used to diagnose engine failures.
        </p>
        <p className="muted small">
          Chess MythLab is operated by Sumit Suman. Questions about personal data: use the contact details in the
          project's SECURITY.md or SUPPORT.md on GitHub.
        </p>
      </div>
    </div>
  );
}
