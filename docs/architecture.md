# Engineering decisions

- Custom CMS rather than Strapi: keep one API, one schema, and one deployment.
- SQLAlchemy supports SQLite for local quick start and PostgreSQL for persistent cloud use.
- Authenticated editing and explicit state transitions prevent accidental public exposure. The admin role can perform the full demo; the editor and reviewer roles separate duties when enabled.
- Imports sanitize before persistence. Only published, unexpired pages are accessible without a token. HTML output uses a restrictive content security policy.
- Regex redaction is a demonstration, not full PII recognition. Original documents are not retained; private image bytes are re-encoded but visual content is not redacted.
- External link checks do not perform outbound requests; a future worker must guard against SSRF, redirects, private IP addresses, DNS rebinding and resource exhaustion.
- LLM uses only a server-configured endpoint. No provider credentials reach the browser. Fallback is intentionally labeled; rewrite is disabled without a model.
- Next milestones: individual accounts and approval ownership; Alembic and optimistic locking; Redis/Celery jobs and progress; Presidio and human review; pgvector embeddings; asset management and retention controls; SharePoint migration adapter.
