# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 0.3.x | Yes |

Only the latest release receives fixes.

## Security model

The same code runs in one of two modes, chosen with `CHESSMYTHLAB_MODE`.

**Local mode** (the default) is a single-user application on one machine:

- The API binds to `127.0.0.1` by default and has no authentication. Exposing a local-mode API on a network interface or the internet is not a supported configuration.
- It makes no outbound network calls at runtime and collects no telemetry.
- It needs no secrets or API keys. Local configuration lives in `.env`, which is excluded from version control.
- User input (FEN, PGN, move lists, PGN headers) is validated with size limits before processing and is never executed.
- An optional chess engine path from `.env` is executed as a subprocess without a shell; only a trusted engine binary should be configured.

**Public mode** is the hosted service at <https://chess.sumitsuman.com>. Its controls are described in [docs/architecture/PUBLIC_MODE.md](docs/architecture/PUBLIC_MODE.md). In short:

- The API is reachable only through a Cloudflare Tunnel; the server publishes no web ports.
- Visitors without an account can use the board, curated datasets and small engine analyses. Signing in uses GitHub OAuth with PKCE; sessions are server-side, and the cookie is Secure, HttpOnly and SameSite=Lax. The GitHub calls during sign-in are the only outbound requests the application makes.
- Every user-owned object is checked against its owner; another account's object answers 404.
- Machine diagnostics, storage status, engine registration, profile creation, engine checks and logs, and server file paths do not exist in public mode. Stockfish is installed and registered by the administrator only.
- Requests are rate-limited, engine use is capped per tier, and every background job has a run-time limit, cancellation and recovery.
- Responses never contain server paths or internal error details.

## Reporting a vulnerability

Report vulnerabilities privately through GitHub's private vulnerability reporting: open the repository's **Security** tab and choose **Report a vulnerability**. Do not open a public issue for security problems.

Please include the affected version, a description of the issue, steps to reproduce and the potential impact.

Reports are reviewed by the maintainer on a best-effort basis. Confirmed issues are fixed in a new release and credited in the changelog unless anonymity is requested.

## Out of scope

- Issues that require a local-mode API to be exposed beyond `127.0.0.1` (public mode is in scope)
- Vulnerabilities in a user-supplied engine binary
- Vulnerabilities in third-party packages that are already publicly known (these are handled by updating dependencies)
