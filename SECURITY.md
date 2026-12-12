# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | Yes |

Only the latest release receives fixes.

## Security model

Chess MythLab is a local, single-user application:

- The API binds to `127.0.0.1` by default and has no authentication. Exposing it on a network interface or the internet is not a supported configuration.
- It makes no outbound network calls at runtime and collects no telemetry.
- It needs no secrets or API keys. Local configuration lives in `.env`, which is excluded from version control.
- User input (FEN, PGN, move lists, PGN headers) is validated with size limits before processing and is never executed.
- An optional chess engine path from `.env` is executed as a subprocess without a shell; only a trusted engine binary should be configured.

## Reporting a vulnerability

Report vulnerabilities privately through GitHub's private vulnerability reporting: open the repository's **Security** tab and choose **Report a vulnerability**. Do not open a public issue for security problems.

Please include the affected version, a description of the issue, steps to reproduce and the potential impact.

Reports are reviewed by the maintainer on a best-effort basis. Confirmed issues are fixed in a new release and credited in the changelog unless anonymity is requested.

## Out of scope

- Issues that require the API to be exposed beyond `127.0.0.1`
- Vulnerabilities in a user-supplied engine binary
- Vulnerabilities in third-party packages that are already publicly known (these are handled by updating dependencies)
