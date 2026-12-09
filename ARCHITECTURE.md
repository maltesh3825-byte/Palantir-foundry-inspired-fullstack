# 🏛️ Architecture Documentation: Generic Enterprise Data Platform Prototype
*Industry-Independent Modular Monolithic Backend Inspired by Palantir Foundry*

---

## 1. Overview
This document presents the 6 core architectural diagrams and component communication specifications for the **Generic Enterprise Data Platform Prototype**. All diagrams accurately reflect the implemented FastAPI + SQLAlchemy + Pandas + SQLite/PostgreSQL prototype.

---

## 2. Required Architecture Diagrams

### Diagram 1: Overall Monolithic Architecture
Illustrates a classic monolithic deployment where all presentation routing, business logic, data processing, and persistence run inside a single unified process backed by one relational database.

```mermaid
flowchart LR
    Client["Client / Browser / API Consumer"] -->|HTTP / JSON| Monolith

    subgraph Monolith ["Single Deployable Backend Process (Python / FastAPI)"]
        direction TB
        API["API & Middleware Layer"]
        Logic["Business Logic & Data Processing"]
        Data["ORM & Data Access Layer"]
        API --> Logic --> Data
    end

    Data -->|SQL / Transactions| DB[("Shared Relational Database<br/>(SQLite / PostgreSQL)")]
```

---

### Diagram 2: Modular Monolithic Backend Structure
Illustrates how the monolith is internally structured into decoupled layers and modules without network boundaries.

```mermaid
flowchart TB
    Client["Client / TestClient"] --> MW["Middleware Layer<br/>(RequestLoggingAndTimingMiddleware)"]
    MW --> Auth["Auth & RBAC Guard<br/>(get_current_user, require_roles)"]
    Auth --> Routes["API Routes & Controllers<br/>(/organizations, /auth, /connectors, /datasets, /pipelines, /ontology, /analytics, /audit-logs)"]

    subgraph Services ["Service Layer (Business Logic)"]
        PipeSvc["DataPipelineService<br/>(Ingestion, Cleaning, Transform)"]
        AnalyticSvc["AnalyticsService<br/>(Cross-Tenant Metrics)"]
    end

    Routes --> PipeSvc & AnalyticSvc

    subgraph Repos ["Repository Layer (Tenant-Scoped Data Access)"]
        DSRepo["DatasetRepository"]
        OntRepo["OntologyRepository"]
        AuditRepo["AuditRepository"]
    end

    PipeSvc & AnalyticSvc --> Repos
    Repos --> Models["SQLAlchemy ORM Models & Pydantic Schemas"]
    Models --> DB[("SQLite (Default) / PostgreSQL (Optional)")]
```

---

### Diagram 3: Backend Request-Response Lifecycle
Traces the exact path of an HTTP request through every layer of the backend:
`Client → HTTP Request → API Endpoint → Middleware → Authentication & Authorization → Input Validation → Business Logic → Repository → Database → JSON Response → Client`.

```mermaid
sequenceDiagram
    autonumber
    actor Client as Client (TestClient / Frontend)
    participant EP as API Endpoint (FastAPI)
    participant MW as Middleware (Timing & Logging)
    participant Auth as Auth & RBAC Guard
    participant Val as Pydantic Validation
    participant Svc as Service Layer (Business Logic)
    participant Repo as Repository Layer
    participant DB as SQLite / PostgreSQL

    Client->>EP: HTTP Request (Method, Path, Headers, JSON)
    EP->>MW: Intercept Request (start timer)
    MW->>Auth: Verify Bearer Token & User Role
    alt Invalid Token or Insufficient Role
        Auth->>DB: Write AuditLog (RBAC_DENIED)
        Auth-->>Client: HTTP 401 / 403 JSON Error
    else Authorized
        Auth->>Val: Validate Payload against Pydantic Schema
        alt Schema Validation Error
            Val-->>Client: HTTP 422 Unprocessable Entity
        else Valid Input
            Val->>Svc: Execute Domain Business Logic
            Svc->>Repo: Perform Tenant-Scoped Query / Mutation
            Repo->>DB: Execute SQL (INSERT / SELECT / UPDATE)
            DB-->>Repo: Return Rows / Committed ORM Objects
            Repo-->>Svc: Return Domain Entities
            Svc-->>EP: Return Result DTO
            EP-->>MW: Attach X-Process-Time-Ms & Log Status
            MW-->>Client: HTTP 200 / 201 JSON Response
        end
    end
```

---

### Diagram 4: Enterprise Data Ingestion and Processing Pipeline
Shows how heterogeneous external sources (CSV, JSON, Simulated REST API) are ingested, staged as raw data, cleaned with Pandas, and materialized into configurable Ontology objects.

```mermaid
flowchart LR
    subgraph Sources ["External Sources"]
        CSV["CSV Files<br/>(Departments, Products)"]
        JSON["JSON Files<br/>(Employees)"]
        API["REST API Connector<br/>(Simulated Transactions)"]
    end

    Ext["ConnectorExtractor<br/>(Read Raw Records)"]
    Raw[("RawRecord Table<br/>(Immutable JSON + batch_id)")]

    subgraph Clean ["Pandas Validation & Transformation"]
        Trim["1. Trim String Whitespace"]
        Dedupe["2. Drop Duplicates on primary_key"]
        Impute["3. Impute Nulls (median / default)"]
        Trim --> Dedupe --> Impute
    end

    Ont[("Ontology ObjectInstance & ObjectLink<br/>(Processed Entity Storage)")]
    Report["Analytics & Matplotlib Charts"]

    CSV & JSON & API --> Ext
    Ext --> Raw
    Ext --> Clean
    Clean --> Ont
    Ont --> Report
```

---

### Diagram 5: Database Interaction and Relationships (ERD)
Illustrates the 11 generic, industry-independent relational tables, primary keys, foreign keys, and relationships.

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ USERS : "employs"
    ORGANIZATIONS ||--o{ DATA_CONNECTORS : "owns"
    ORGANIZATIONS ||--o{ DATASET_DEFINITIONS : "catalogs"
    ORGANIZATIONS ||--o{ OBJECT_TYPES : "defines"
    ORGANIZATIONS ||--o{ LINK_TYPES : "defines"
    ORGANIZATIONS ||--o{ AUDIT_LOGS : "logs"

    DATA_CONNECTORS ||--o{ DATASET_DEFINITIONS : "supplies"
    DATASET_DEFINITIONS ||--o{ RAW_RECORDS : "stages"
    DATASET_DEFINITIONS ||--o{ PIPELINE_RUNS : "tracks"
    DATASET_DEFINITIONS ||--o{ OBJECT_INSTANCES : "populates"

    OBJECT_TYPES ||--o{ OBJECT_INSTANCES : "instantiates"
    OBJECT_TYPES ||--o{ LINK_TYPES : "connects"
    LINK_TYPES ||--o{ OBJECT_LINKS : "instantiates"
    OBJECT_INSTANCES ||--o{ OBJECT_LINKS : "links"
```

---

### Diagram 6: Evolution from Monolithic to Distributed Architecture
Illustrates the research roadmap for scaling the prototype into a cloud-native distributed system.

```mermaid
flowchart TB
    subgraph Phase1 ["Phase 1: Current Prototype (Modular Monolith)"]
        M1["Single FastAPI Process<br/>(API + Pandas Pipeline)"]
        DB1[("SQLite / Single PostgreSQL")]
        M1 --> DB1
    end

    subgraph Phase2 ["Phase 2: Horizontally Scaled Monolith"]
        LB["Load Balancer"]
        W1["FastAPI Worker 1"]
        W2["FastAPI Worker 2"]
        Cache[("Redis Cache")]
        PG_P[("PostgreSQL Primary")]
        PG_R[("PostgreSQL Read Replica")]
        LB --> W1 & W2
        W1 & W2 --> Cache
        W1 & W2 --> PG_P
        PG_P -.->|Replication| PG_R
    end

    subgraph Phase3 ["Phase 3: Cloud-Native Distributed Platform"]
        GW["API Gateway & Auth (OIDC)"]
        SvcAPI["Operational API Service"]
        MQ[["Message Queue / Kafka"]]
        Spark["Distributed Compute (Spark / Ray)"]
        Lake[("Cloud Object Storage<br/>(Iceberg / Parquet)")]
        GW --> SvcAPI
        SvcAPI --> MQ --> Spark --> Lake
    end

    Phase1 ==>|"Add LB, Cache & Replicas"| Phase2
    Phase2 ==>|"Extract Async Workers & Lakehouse"| Phase3
```

---

## 3. Component Communication Summary
- **Routes ↔ Controllers**: FastAPI routes bind HTTP paths/methods to controller functions and inject `db: Session` and `current_user: User` dependencies.
- **Controllers ↔ Services**: Controllers pass validated Pydantic DTOs to services and convert service exceptions into HTTP responses.
- **Services ↔ Repositories**: Services invoke tenant-scoped repository methods (`DatasetRepository`, `OntologyRepository`) to execute atomic database transactions.
- **Repositories ↔ Database**: Repositories use SQLAlchemy ORM and `SessionLocal` to execute parameterized SQL against SQLite (default) or PostgreSQL (optional).
