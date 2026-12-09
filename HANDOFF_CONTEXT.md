# Project Handoff Context: Generic Enterprise Data Platform Prototype

## Project Summary
- **Goal**: Architecture research & proof-of-concept for a **generic, industry-independent enterprise data platform** inspired by Palantir Foundry, built as a **Modular Monolith** in Python + FastAPI + SQLAlchemy + Pydantic + Pandas + Matplotlib.
- **Database**: 11 generic, industry-independent tables (`organizations`, `users`, `data_connectors`, `dataset_definitions`, `raw_records`, `pipeline_runs`, `object_types`, `object_instances`, `link_types`, `object_links`, `audit_logs`). Uses SQLite by default for Google Colab; PostgreSQL supported via `DATABASE_URL`.
- **Security**: Zero hardcoded secrets/passwords (`secrets.token_hex(32)` / `secrets.token_urlsafe(12)` at runtime), PBKDF2-HMAC password hashing, HMAC-SHA256 bearer tokens, RBAC (`ADMIN`, `EDITOR`, `ANALYST`, `VIEWER`), strict `organization_id` tenant isolation, and `AuditLog` tracking.

## Deliverables in This Folder
- `enterprise_data_platform_prototype.ipynb` — 15-section, 27-cell Google Colab notebook (all 12 code cells executed sequentially & verified).
- `standalone_prototype.py` — Standalone FastAPI modular monolith + `TestClient` end-to-end demo (verified exit code `0`).
- `ARCHITECTURE.md` — 6 Mermaid architecture diagrams (Monolithic, Modular Monolith, Request-Response Lifecycle, Ingestion Pipeline, Database ERD, Distributed Evolution).
- `TECHNICAL_RESEARCH_REPORT.md` — Research report on monolithic architecture, component roles, data flow, batch vs. real-time processing, DB architecture, and distributed scalability.
- `TECHNICAL_SUMMARY.md` — Implemented vs. simulated breakdown, limitations, cloud deployment requirements, and distributed evolution.
- `data/` — Generic sample datasets (`acme_departments.csv`, `acme_employees.json`, `nova_products.csv`).

## Verified Behavior
- **Org A (`Acme Enterprise`)**: Configured `Department` (CSV) & `Employee` (JSON) ObjectTypes + `WORKS_IN` LinkType.
- **Org B (`Nova Retail Group`)**: Configured `Product` (CSV) & `Transaction` (simulated REST API) ObjectTypes on the same backend.
- **Security Checks**: `401` (missing token), `403` (`VIEWER` RBAC block), `404` (cross-tenant dataset block + `TENANT_ISOLATION_BLOCK` audit log), `422` (Pydantic validation).
