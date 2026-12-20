// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { useCallback, useEffect, useState } from "react";

import { ENGINE_VERSION } from "../analysis/engine";
import { api } from "../services/api";
import { useSession } from "../services/session";
import { SupportDialog } from "../support/SupportDialog";
import type { About } from "../types/api";

// Frontend components bundled into the built application.
const FRONTEND_COMPONENTS = [
  { name: "React", licence: "MIT" },
  { name: "react-chessboard", licence: "MIT" },
  { name: "chess.js (move rules on the public site)", licence: "BSD-2-Clause" },
  { name: "Vite", licence: "MIT" },
  { name: "IBM Plex Sans and Mono", licence: "SIL Open Font License 1.1" },
  { name: "Source Serif 4", licence: "SIL Open Font License 1.1" },
  { name: "qrcode-generator (the QR code in the Support dialog)", licence: "MIT" },
];

export function AboutPage() {
  const { isStatic } = useSession();
  const [about, setAbout] = useState<About | null>(null);
  const [supportOpen, setSupportOpen] = useState(false);
  const closeSupport = useCallback(() => setSupportOpen(false), []);

  useEffect(() => {
    if (isStatic) return; // the public site has no server to describe
    const controller = new AbortController();
    api.about(controller.signal).then(setAbout).catch(() => setAbout(null));
    return () => controller.abort();
  }, [isStatic]);

  return (
    <div className="page page--narrow">
      <h1 className="page__title">
        Chess <em>Myth</em>Lab
      </h1>
      <p className="lede">Don't just believe chess principles. Test them.</p>

      <div className="card prose">
        <p>
          Chess MythLab is a computational laboratory for chess. It turns widely repeated chess principles into
          controlled, reproducible experiments and reports what the evidence supports, contradicts or leaves
          open, always together with the conditions under which it was measured.
        </p>
        <p>
          Chess MythLab is created, owned and maintained by <strong>Sumit Suman</strong>. The research engine and
          machine-learning components are developed as part of this project. Chess engines such as Stockfish
          are optional external programs used as measuring instruments; they are not part of Chess MythLab.
        </p>
        <p>
          Current release: version {about?.version ?? "0.3.0"}. Implemented so far: the analysis board with full
          chess rules, FEN and PGN import and export, position features, datasets built reproducibly with resumable
          background jobs, local engine integration with immutable profiles, benchmarks, a determinism check and
          capped analysis, and the experiment builder, which designs, checks and locks experiments. Running
          experiments, evidence reports and machine-learning features are in development.
        </p>
        <p>
          The research lab runs on a local computer, where datasets, experiments and Stockfish live. This public
          site has no server: the analysis board works in the browser, and research appears here once it has been
          published from the lab. The game review runs Stockfish compiled to WebAssembly in the browser, as a
          separate program in its own Web Worker.
        </p>
        <p className="muted">Copyright © 2026 Sumit Suman. All rights reserved.</p>
      </div>

      <div className="card">
        <h2 className="card__title">Third-party software</h2>
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Component</th>
              <th scope="col">Version</th>
              <th scope="col">Licence</th>
            </tr>
          </thead>
          <tbody>
            {(about?.components ?? []).map((c) => (
              <tr key={c.name}>
                <th scope="row">{c.name}</th>
                <td className="mono">{c.version ?? "n/a"}</td>
                <td>{c.licence}</td>
              </tr>
            ))}
            {FRONTEND_COMPONENTS.map((c) => (
              <tr key={c.name}>
                <th scope="row">{c.name}</th>
                <td className="mono">bundled</td>
                <td>{c.licence}</td>
              </tr>
            ))}
            <tr>
              <th scope="row">Stockfish.js {ENGINE_VERSION} (game review engine, a separate program, served unmodified)</th>
              <td className="mono">/engine/</td>
              <td>GPL-3.0</td>
            </tr>
          </tbody>
        </table>
        <p className="muted small">
          Full notices: THIRD_PARTY_NOTICES.md in the repository. The chess.js licence ships with this site:{" "}
          <a href="/licences/chess.js-LICENSE.txt">chess.js licence</a>. The Stockfish engine comes with its licence
          and the location of its complete source code: <a href="/engine/NOTICE.txt">Stockfish notice and source</a>,{" "}
          <a href="/engine/COPYING.txt">GNU General Public License</a>. The QR code library&apos;s licence:{" "}
          <a href="/licences/qrcode-generator-LICENSE.txt">qrcode-generator licence</a>. Puzzles come from the Lichess
          puzzle database (database.lichess.org), released under CC0.
        </p>
      </div>
      <p className="about__support small">
        <button type="button" className="link-button" onClick={() => setSupportOpen(true)}>
          Support
        </button>
      </p>
      {supportOpen ? <SupportDialog onClose={closeSupport} /> : null}
    </div>
  );
}
