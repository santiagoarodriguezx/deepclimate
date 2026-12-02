# Security

## Jev access boundary

`POST /api/agent/query` requires `DEEPCLIMATE_INTERNAL_API_KEY` and returns unavailable when that secret is not configured. The browser uses a same-origin Next.js route that checks shared HTTP Basic credentials, validates the configured origin, rejects non-JSON/oversized bodies, and forwards the internal key server-side. The browser never receives the internal key. Request size and timeout are bounded.

The Basic credentials are shared by all users. They do not provide individual accounts, MFA, reliable session revocation, or per-user audit. Request budgets are in-process and do not coordinate multiple frontend/API instances. For any network exposure, use HTTPS, keep FastAPI private behind a trusted proxy, configure proxy-level rate limiting and credential protection, and use unique long secrets. The supplied Compose ports bind to loopback.

## Secrets and data sent externally

- `.env` and `frontend/.env.local` are local configuration and must remain untracked. Use the example files as templates; do not copy credentials into `NEXT_PUBLIC_*` variables.
- Rotate any credential that was accidentally committed or shared. Removing it from a later commit does not revoke it.
- NVIDIA/OpenRouter API keys are read on the server. A remote explanation sends the user question and selected tool evidence to that provider.
- Logs should contain provider names, status, error class and latency, not API keys, authorization headers, or raw provider secrets.
- Source-run audit data may contain the prompt/evidence submitted for a remote explanation; restrict database and backup access accordingly.

## Deployment controls

The default CORS policy is limited to configured frontend origins and common read/write methods. It is not an authentication layer for the read-only data API. Do not bind the service directly to a public interface without a TLS-terminating gateway and access policy. Keep database files, raw archives, model artifacts, and backups out of static web roots and Git.

There is no multi-tenant authorization system or formal threat model in this deployment. Treat the application as a restricted internal service until those controls are implemented and reviewed.
