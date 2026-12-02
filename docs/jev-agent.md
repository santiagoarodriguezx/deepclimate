# Jev agent

Jev combines an intent planner, typed environmental tools, and a deterministic policy engine. Tool results provide the evidence. The optional language model rewrites that evidence into prose; it cannot create a measurement, select a source result that was not returned, or promote a candidate model.

```mermaid
sequenceDiagram
  actor User
  participant Proxy as Next.js authenticated proxy
  participant Agent as Jev planner / executor
  participant Tools as Typed environmental tools
  participant DB as Project database
  participant LLM as Optional remote explainer
  User->>Proxy: Question
  Proxy->>Agent: Authenticated, bounded request
  Agent->>Tools: Read-only evidence queries
  Tools->>DB: Read station, source, model, event data
  DB-->>Tools: Persisted evidence
  Tools-->>Agent: Typed results and diagnostics
  Agent->>DB: Persist policy/decision and provider-run metadata
  opt A remote explainer is configured
    Agent->>LLM: User question + evidence summary
    LLM-->>Agent: Explanation
  end
  Agent-->>Proxy: Evidence-grounded answer
  Proxy-->>User: JSON response
```

The planner handles source catalog state, worker leases/runs, model registry metrics, station cluster summaries, source freshness by variable, training eligibility, station and regional forecasts, event/anomaly summaries, and descriptive correlations. Its tool dispatch is an explicit allowlist; new tools must be added deliberately. Read-only tool limits bound station history requests. Ingestion and model-promotion decisions are made by `JevDecisionEngine` and persisted as audit records. A configured language model is not itself the policy authority.

Each executed tool records its name, bounded planned arguments, success/error class and measured latency in the response trace. Backend logs carry the request ID. Tool exceptions are logged internally with their stack trace but return a generic message and exception class to the synthesis context, so SQL and provider error text is not forwarded to a remote explainer.

Ingestion outcomes are explicit: `allow` authorizes a due source, `retry` authorizes a due source after a failed or partial run, `defer` records that it is not due, `skip` records a disabled source, and `quarantine` rejects an unregistered source ID. Each decision records the policy version and input evidence. The resulting `source_runs.metadata.policy.decision_id` links the durable run result back to its decision; the run status and error remain the execution result. The policy reads the same `*_ENABLED` environment flags used by the scheduler, so manual entry points also fail closed when a source is disabled.

## Provider behavior

NVIDIA NIM is preferred when `NVIDIA_API_KEY` is configured; OpenRouter is the alternate remote explanation provider. Without either, Jev returns a deterministic summary. The question and a compact evidence summary leave the deployment when remote explanation runs; do not submit sensitive personal information. Actual provider calls record provider/model/domain, status, latency and bounded request/response metadata in source-run history. API responses expose only safe metadata and length information.

No Typesafe integration is enabled because this checkout does not contain a verified endpoint, SDK, or message contract. NVIDIA weather models with incompatible input domains are not used to claim local forecasts for Medellín. See [security](security.md) for the access boundary.
