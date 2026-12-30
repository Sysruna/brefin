# Security Policy

[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/Sysruna/brefin/badge)](https://securityscorecards.dev/viewer/?uri=github.com/Sysruna/brefin)

## Reporting a Vulnerability
Please report security issues privately to `space@sysruna.com`. Do not open public issues for active vulnerabilities.

## Security Defaults
- Secrets, bearer tokens, and webhook signing keys are read strictly from environment variables (or `Sysruna/safedok` late binding in deployment).
- Stored titles/bodies are scrubbed for accidental `Bearer`, `api_key`, `token`, `secret`, and `password` values before persistence.
- RSS/Atom XML parsing explicitly rejects `<!DOCTYPE` and `<!ENTITY` declarations to block XXE.
- Optional Bearer token checks use constant-time comparison (`hmac.compare_digest`).
