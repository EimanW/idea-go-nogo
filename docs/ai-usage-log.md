| Date | Tool | What I asked for | What I changed | Why |
|---|---|---|---|---|
| 2026-12-05 | Copilot Fusion | Build M11 verdict engine, shared schemas, tests, Dockerfile, PR workflow | Made it use the 3.12 venv instead of system 3.14; reviewed gate order and the worked example test | Match CI Python version; verdict logic must follow spec section 5 exactly |
| 2026-12-05 | Copilot | Build M2 profile/session/cache data layer | Added SQLAlchemy models and migrations, repository-backed services, Redis caching, readiness checks, tests, and local database services | Persist gateway profiles and runs safely; prevent cache reuse across profile or rubric versions |
| 2026-12-05 | Copilot | Build M1 API Gateway over the M2 data layer | Added JWT/bcrypt auth, protected API routes, orchestrator clients, request controls, metrics, and API tests | Provide the browser a single authenticated entrance with ownership and downstream boundaries |
