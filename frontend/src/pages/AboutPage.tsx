// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { useEffect, useState } from "react";

import { api } from "../services/api";
import type { About } from "../types/api";

// Frontend components bundled into the built application.
const FRONTEND_COMPONENTS = [
  { name: "React", licence: "MIT" },
  { name: "react-chessboard", licence: "MIT" },
  { name: "Vite", licence: "MIT" },
  { name: "IBM Plex Sans and Mono", licence: "SIL Open Font License 1.1" },
  { name: "Source Serif 4", licence: "SIL Open Font License 1.1" },
];

export function AboutPage() {
  const [about, setAbout] = useState<About | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    api.about(controller.signal).then(setAbout).catch(() => setAbout(null));
    return () => controller.abort();
  }, []);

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
          Current release: version {about?.version ?? "0.3.0"}. Implemented so far: the position explorer with
          full chess rules, FEN and PGN import and export, position features, the Position Foundry for building,
          auditing, filtering and exporting position datasets with resumable background jobs, local engine
          integration with immutable profiles, benchmarks, a determinism check and capped analysis, storage safety
          checks and system diagnostics. Experiment, simulation and machine-learning features are in development.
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
          </tbody>
        </table>
        <p className="muted small">Full notices: THIRD_PARTY_NOTICES.md in the repository.</p>
      </div>
    </div>
  );
}
