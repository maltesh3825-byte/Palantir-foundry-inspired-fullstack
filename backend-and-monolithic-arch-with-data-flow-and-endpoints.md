# 🏛️ Enterprise Data Platform Prototype — Architecture, Data Flow & Technical Overview

> **Purpose:** Executive & technical walkthrough of the **Generic, Industry-Independent Enterprise Data Platform** prototype (inspired by Palantir Foundry), covering the **Modular Monolithic Architecture**, **Backend Framework**, **API Endpoints**, **End-to-End Data Flow (`Client → Server → Backend → Database → End Users`)**, **Database Design**, and **Full-Stack Operational UI**.

---

## 1. Executive Summary

Instead of building a single-purpose backend with hardcoded tables (like `employees` or `products`), this platform treats **data sources, cleaning rules, business entities (`ObjectTypes`), and relationships (`LinkTypes`) as runtime metadata**.

As a result, **multiple organizations from completely different industries** share the exact same backend and database schema with strict tenant isolation:
- **Tenant A — Acme Enterprise (HR Domain):** Ingests `Department` (CSV) and `Employee` (JSON), cleans records with Pandas, and links them via `WORKS_IN`.
- **Tenant B — Nova Retail Group (Retail Domain):** Ingests `Product` (CSV) and `Transaction` (simulated REST API) and links them via `PURCHASED_PRODUCT`.

On top of the backend, the full-stack prototype integrates **5 Palantir Foundry-inspired operational views** (**Quiver**, **Vertex**, **Workshop**, **Contour**, and **Data Lineage**) served directly from FastAPI.

---

## 2. Modular Monolithic Architecture

### Why a Modular Monolith?
For an early-stage platform, a **Modular Monolith** delivers the cleanest engineering tradeoff:
- **Single Deployable Process:** All API routing, authentication, data ingestion, Pandas transformation, and database access run inside one FastAPI process—eliminating distributed network hops, microservice orchestration overhead, and cross-service transaction failures.
- **Clean Internal Boundaries:** Code is separated into distinct layers (**Middleware → Routes → Auth/RBAC → Pydantic Validation → Services → Repositories → ORM/Database**).
- **Future Extraction Ready:** Because `DataPipelineService`, `AnalyticsService`, and `OntologyRepository` have clear interfaces, any heavy module (like batch pipelines) can later be extracted into an independent worker service without rewriting the rest of the system.

### Diagram 1: Modular Monolithic System Architecture

```text
+-----------------------------------------------------------------------------------+
|                              END USERS & CLIENTS                                  |
|   Web Browser UI (Quiver · Vertex · Workshop · Contour · Lineage)  |  TestClient  |
+-----------------------------------------------------------------------------------+
                                          |
                                          | HTTP / JSON + Bearer Token
                                          v
+-----------------------------------------------------------------------------------+
|               UVICORN ASGI SERVER + FASTAPI MODULAR MONOLITH (Port 8000)          |
|                                                                                   |
|  1. Middleware Layer   : RequestLoggingAndTimingMiddleware (X-Process-Time-Ms)    |
|  2. API Router         : /api/v1/* REST Endpoints                                 |
|  3. Security & RBAC    : get_current_user() + require_roles([ADMIN, EDITOR, ...]) |
|  4. Validation (DTOs)  : Pydantic BaseModel Schemas (HTTP 422 on invalid input)   |
|  5. Business Logic     : DataPipelineService, ConnectorExtractor, PandasCleaner,  |
|                          AnalyticsService                                         |
|  6. Repositories       : DatasetRepository, OntologyRepository, AuditRepository   |
+-----------------------------------------------------------------------------------+
                                          |
                                          | SQLAlchemy ORM / Parameterized SQL
                                          v
+-----------------------------------------------------------------------------------+
|                             SHARED RELATIONAL DATABASE                            |
|               SQLite (Zero-Config Default) / PostgreSQL (DATABASE_URL)            |
+-----------------------------------------------------------------------------------+
```

---

## 3. Backend Framework & Technology Stack

| Layer | Technology | Role in This Prototype |
| :--- | :--- | :--- |
| **Web Framework** | **FastAPI** + **Starlette** | Async-capable REST routing (`APIRouter`), dependency injection (`Depends`), OpenAPI docs (`/docs`), and HTTP middleware. |
| **ASGI Server** | **Uvicorn** | Serves the FastAPI backend and static frontend assets over HTTP (`127.0.0.1:8000`). |
| **Validation / DTOs** | **Pydantic** (`BaseModel`, `Field`) | Enforces strict input types, regex patterns, and length constraints before business logic executes. |
| **ORM & Database** | **SQLAlchemy** + **SQLite / PostgreSQL** | Maps 11 relational tables to Python classes; defaults to zero-config SQLite, switches to PostgreSQL via `DATABASE_URL`. |
| **ETL & Cleaning** | **Pandas** + **NumPy** | Performs whitespace trimming, primary-key deduplication, and median/default null imputation driven by dataset metadata. |
| **Security** | `hashlib` (PBKDF2-HMAC), `hmac`, `base64` | Password hashing, HMAC-SHA256 bearer tokens, Role-Based Access Control (`ADMIN`, `EDITOR`, `ANALYST`, `VIEWER`), and `AuditLog` tracking. |
| **Frontend UI** | **HTML5 / CSS3 / Vanilla JS + SVG** | Zero-build-step interactive suite served from FastAPI (`/`) with live SVG graphs for **Vertex** and **Data Lineage**. |

---

## 4. End-to-End Data Flow (`Clients → Server → Backend → Database → End Users`)

### A. HTTP Request-Response Lifecycle (Every API Call)

1. **Client (`Browser` / `TestClient`):** Sends an HTTP request (e.g., `POST /api/v1/pipelines/run/1`) with `Authorization: Bearer <token>` and JSON payload.
2. **ASGI Server (`Uvicorn`):** Receives the TCP/HTTP request and hands it to the FastAPI application.
3. **Middleware (`RequestLoggingAndTimingMiddleware`):** Captures `start = time.time()`, forwards the request inward, and on the way out attaches `X-Process-Time-Ms` and `X-Architecture` headers plus structured latency logs.
4. **Routing (`api_router`):** Matches the `/api/v1/...` path and injects a request-scoped database session via `Depends(get_db)`.
5. **Authentication & RBAC (`get_current_user`, `require_roles`):**
   - Verifies the Bearer token’s HMAC-SHA256 signature and loads the active `User` from `users`.
   - Checks `user.role` against allowed roles (e.g., `["ADMIN", "EDITOR"]`). If unauthorized, writes `RBAC_DENIED` to `audit_logs` and returns `HTTP 403`.
6. **Pydantic Validation:** Validates the JSON body against its schema (e.g., `DatasetCreate`, `ObjectTypeCreate`). Invalid payloads immediately return `HTTP 422 Unprocessable Entity`.
7. **Service & Repository Execution:**
   - Business logic runs in `DataPipelineService` or `AnalyticsService`.
   - Every database query filters by `organization_id == user.organization_id` (enforcing multi-tenant isolation). Cross-tenant access returns `HTTP 404` and logs `TENANT_ISOLATION_BLOCK`.
8. **Database (`SQLite` / `PostgreSQL`):** Executes parameterized SQL (`INSERT`, `SELECT`, `UPDATE`) and commits the transaction.
9. **Response → End User:** FastAPI serializes the result to JSON, `get_db()` closes the session, Middleware attaches timing headers, and the Frontend renders updated charts, Ontology graphs, tables, and audit trails for the end user.

### Diagram 2: Request-Response Sequence Flow (`Client → Server → Backend → DB → End User`)

```text
  End User / Client      Uvicorn + Middleware     Auth & RBAC      Pydantic      Service & Repo      SQLite / Postgres
         |                        |                    |               |               |                     |
         |--- HTTP + Bearer ----->|                    |               |               |                     |
         |                        |--- start timer --->|               |               |                     |
         |                        |                    |-- Verify HMAC |               |                     |
         |                        |                    |   & Role      |               |                     |
         |   [If 401/403] <-------|<-- AuditLog + 401/403              |               |                     |
         |                        |                    |               |               |                     |
         |                        |                    |-- Validate -->|               |                     |
         |   [If 422] <-----------|<------------------ JSON Schema ----|               |                     |
         |                        |                    |               |               |                     |
         |                        |                    |               |-- Execute --->|                     |
         |                        |                    |               |  (org_id      |--- SQL Query ------>|
         |                        |                    |               |   scoped)     |<-- Rows / Commit ---|
         |                        |                    |               |               |                     |
         |<-- JSON + X-Process-Time-Ms ----------------|<--------------|<--------------|                     |
```

---

### B. Data Ingestion & Ontology Materialization Flow

When a pipeline runs (`POST /api/v1/pipelines/run/{dataset_id}`), data moves through 5 stages:
1. **Extract (`ConnectorExtractor`):** Reads raw records from `CSV`, `JSON`, or simulated `REST_API`.
2. **Immutable Raw Staging (`RawRecord`):** Saves every raw record as JSON into `raw_records` tagged with a unique `ingestion_batch_id` so original data is never lost.
3. **Clean & Transform (`PandasDataCleaner`):** Driven by `DatasetDefinition.schema_metadata` (`primary_key`, `impute_rules`), trims string whitespace, drops duplicate primary keys, and fills missing values (e.g., `median` or default string).
4. **Ontology Materialization (`OntologyRepository.upsert_instance`):** Upserts each cleaned row into `object_instances` linked to its `ObjectType`, and records quality metrics in `pipeline_runs`.
5. **Operational & Analytical Delivery (End Users):** Exposed via REST APIs to **Quiver** (metrics), **Vertex** (network graph), **Workshop** (write-back actions), **Contour** (raw data explorer), and **Data Lineage**.

### Diagram 3: Data Pipeline & End-User Delivery Flow

```text
+-------------------+      +--------------------+      +-------------------------------+
|  EXTERNAL SOURCES |      |   RAW STAGING      |      |    PANDAS CLEANING ENGINE     |
|  - CSV Files      |----->|  raw_records table |----->|  1. Trim string whitespace    |
|  - JSON Files     |      |  (immutable JSON   |      |  2. Drop duplicates on PK     |
|  - Simulated API  |      |   + batch_id)      |      |  3. Impute nulls (median/def) |
+-------------------+      +--------------------+      +-------------------------------+
                                     |                                 |
                                     |                                 v
                                     |                 +-------------------------------+
                                     |                 |  ONTOLOGY & RUN STORAGE       |
                                     |                 |  - object_instances (upsert)  |
                                     |                 |  - object_links (graph edges) |
                                     |                 |  - pipeline_runs (metrics)    |
                                     |                 +-------------------------------+
                                     |                                 |
                                     v                                 v
+--------------------------------------------------------------------------------------+
|                            END-USER FRONTEND DELIVERY                                |
|  [Contour: Raw Explorer]   [Quiver: Analytics]   [Vertex: Graph]   [Workshop]   [Lineage] |
+--------------------------------------------------------------------------------------+
```

---

## 5. API Endpoints Reference (`/api/v1`)

### Core Backend Endpoints (`standalone_prototype.py`)

| Method & Endpoint | Role Required | Status | Purpose |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/health` | Public | `200` | Health check & active DB engine (`SQLite` / `PostgreSQL`) |
| `POST /api/v1/organizations` | Public *(demo)* | `201` | Provision a new tenant organization |
| `POST /api/v1/users` | Public *(demo)* | `201` | Register a user with role (`ADMIN`, `EDITOR`, `ANALYST`, `VIEWER`) |
| `POST /api/v1/auth/login` | Public | `200` | Verify PBKDF2-HMAC password & issue HMAC-SHA256 Bearer token |
| `POST /api/v1/connectors` | `ADMIN`, `EDITOR` | `201` | Register a `CSV`, `JSON`, or `REST_API` connector |
| `POST /api/v1/datasets` | `ADMIN`, `EDITOR` | `201` | Register a dataset with `schema_metadata` (`primary_key`, `impute_rules`) |
| `GET /api/v1/datasets/{dataset_id}` | Authenticated | `200` / `404` | Fetch tenant-scoped dataset (logs `TENANT_ISOLATION_BLOCK` on cross-tenant access) |
| `POST /api/v1/pipelines/run/{dataset_id}` | `ADMIN`, `EDITOR` | `200` | Execute ingestion, raw staging, Pandas cleaning, and Ontology upsert |
| `POST /api/v1/ontology/object-types` | `ADMIN`, `EDITOR` | `201` | Define a dynamic entity type (e.g., `Department`, `Product`) |
| `GET /api/v1/ontology/object-types/{type_id}/objects` | Authenticated | `200` | List materialized `ObjectInstances` for an `ObjectType` |
| `POST /api/v1/ontology/link-types` | `ADMIN`, `EDITOR` | `201` | Define a relationship type (e.g., `WORKS_IN`, `PURCHASED_PRODUCT`) |
| `POST /api/v1/ontology/links` | `ADMIN`, `EDITOR` | `201` | Create an `ObjectLink` between two `ObjectInstances` |
| `GET /api/v1/analytics/summary` | All Roles | `200` | Tenant-scoped counts of datasets, types, instances, and links |
| `GET /api/v1/audit-logs` | `ADMIN` only | `200` | Retrieve immutable security & pipeline audit trail |

### Full-Stack UI & Foundry-Suite Endpoints (`app_server.py`)

| Method & Endpoint | Role Required | Purpose |
| :--- | :--- | :--- |
| `GET /` | Public | Serves the integrated web frontend (`frontend/index.html`) |
| `GET /api/v1/organizations/me` | Authenticated | Current user & active tenant profile |
| `GET /api/v1/connectors` & `GET /api/v1/datasets` | Authenticated | Lists tenant connectors and datasets |
| `GET /api/v1/pipelines/runs` | Authenticated | Pipeline execution history & data quality metrics |
| `GET /api/v1/analytics/overview` | Authenticated | Combined Ontology summary + cumulative Pandas cleaning totals (**Quiver**) |
| `GET /api/v1/ontology/object-types`, `/link-types`, `/links` | Authenticated | Lists schema types and enriched relationships |
| `GET /api/v1/ontology/graph` | Authenticated | Full nodes & edges payload for the **Vertex** interactive graph |
| `POST /api/v1/ontology/objects/{id}/action` | `ADMIN`, `EDITOR` | **Workshop** operational write-back action + `WORKSHOP_ACTION` audit log |
| `GET /api/v1/datasets/{id}/raw-records` | Authenticated | Pre-cleaning staged rows for **Contour** exploration |
| `GET /api/v1/lineage` | Authenticated | Connector → Dataset → PipelineRun → ObjectType graph (**Data Lineage**) |
| `POST /api/v1/demo/reset` & `GET /api/v1/demo/accounts` | Public *(demo)* | Reset & seed demo tenants for interactive walkthroughs |

---

## 6. Database Architecture (11 Generic Tables)

All 11 tables are industry-independent and scoped by `organization_id` to guarantee multi-tenant isolation.

### Diagram 4: Entity-Relationship Diagram (11 Generic Tables)

```text
                       +-------------------+
                       |   organizations   |  <-- Tenant Boundary (organization_id)
                       +-------------------+
                          |   |   |   |   |
        +-----------------+   |   |   |   +--------------------+
        v                     v   |   v                        v
  +-----------+    +---------------+  +--------------+   +------------+
  |   users   |    |data_connectors|  | object_types |   | audit_logs |
  +-----------+    +---------------+  +--------------+   +------------+
                          |               |       |
                          v               |       +-------------------+
                +--------------------+    |                           v
                |dataset_definitions |    |                    +------------+
                +--------------------+    |                    | link_types |
                   |       |       |      |                    +------------+
        +----------+       |       |      v                           |
        v                  v       +--> +------------------+          |
  +------------+   +-------------+      | object_instances |          |
  |raw_records |   |pipeline_runs|      +------------------+          |
  +------------+   +-------------+               |                    |
                                                 v                    v
                                              +------------------------+
                                              |      object_links      |
                                              +------------------------+
```

---

## 7. Key Features Highlighted by This Prototype

1. **Multi-Tenant Isolation:** Verified `HTTP 404` when Tenant A requests Tenant B's dataset, automatically logged as `TENANT_ISOLATION_BLOCK`.
2. **Role-Based Access Control (RBAC):** Verified `HTTP 403` when a `VIEWER` attempts write operations (`ObjectType` creation, `Workshop` actions, or reading `AuditLogs`), logged as `RBAC_DENIED`.
3. **Metadata-Driven ETL:** New datasets and cleaning rules (`primary_key`, `impute_rules`) are onboarded via JSON configuration without modifying Python code.
4. **Foundry-Inspired 5-Tool Frontend:**
   - **Quiver:** Dynamic numeric metric analyzer (Count, Sum, Avg, Min, Max) + cleaning charts.
   - **Vertex:** Interactive instance & schema DAG with color-coded icon nodes, curved Bezier edges, Layer toggles, Pan/Zoom, **Search Around**, and Bottom Inspector.
   - **Workshop:** Operational write-back actions on live Ontology objects with audit logging.
   - **Contour:** Raw pre-cleaning table inspector with filtering and point-and-click Group-By aggregations.
   - **Data Lineage:** End-to-end visual dependency graph from Connector to ObjectType.

---

## 8. Prototype Boundaries & Cloud Evolution Roadmap

To maintain strict engineering transparency, here is what is **implemented today** vs. what is **simulated/prototype-only** and how the system scales to production:

| Capability | Current Prototype Status | Production Upgrade Path |
| :--- | :--- | :--- |
| **Multi-Tenancy, RBAC, Ontology, Pandas ETL, UI** | **Implemented & Verified** | Add PostgreSQL Row-Level Security (RLS) & unit/integration test suite |
| **Database Engine** | **SQLite default** (PostgreSQL via `DATABASE_URL`) | Managed **PostgreSQL** Primary + Read Replicas + PgBouncer |
| **Auth Tokens & Onboarding** | **Simplified HMAC-SHA256** (unauthenticated `/organizations` & `/users` for demo) | **OAuth2 / OIDC** (RS256 JWTs with expiry checks & key rotation) |
| **REST_API Connector** | **Simulated** in-memory payload | Real async HTTP client (`httpx`) with retries & secrets vault |
| **Pipeline Execution** | **Synchronous** in-request Pandas execution | Async task queue (**Kafka / SQS**) + distributed compute (**Spark / Ray**) + **Iceberg/Parquet** lakehouse |

### Diagram 5: Evolution from Modular Monolith to Distributed Cloud Architecture *(Future Roadmap)*

```text
  PHASE 1: Current Prototype         PHASE 2: Scaled Monolith           PHASE 3: Distributed Cloud
+----------------------------+    +----------------------------+    +------------------------------+
| Single FastAPI Process     |    | Load Balancer              |    | API Gateway + OIDC Auth      |
| (API + Pandas + UI)        |===>|   -> FastAPI Worker 1 & 2  |===>|   -> Operational API Service |
|         |                  |    |   -> Redis Cache           |    |   -> Kafka / SQS Queue       |
|         v                  |    |   -> Postgres Primary      |    |   -> Spark / Ray Workers     |
| SQLite / 1 Postgres DB     |    |      + Read Replica        |    |   -> S3 / Iceberg Lakehouse  |
+----------------------------+    +----------------------------+    +------------------------------+
```
