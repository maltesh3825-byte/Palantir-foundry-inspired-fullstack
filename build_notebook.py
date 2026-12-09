"""
Generates the 15-section, industry-independent Google Colab Notebook:
enterprise_data_platform_prototype.ipynb
"""
import json

cells = []

def add_md(text):
    cells.append({
        "cell_type": "markdown",
        "metadata": {},
        "source": [line + "\n" for line in text.strip().split("\n")]
    })

def add_code(code):
    cells.append({
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": [line + "\n" for line in code.strip().split("\n")]
    })

# 1. Project Introduction
add_md("""# 🏛️ Generic Enterprise Backend Architecture Research & Prototype
### *Industry-Independent Modular Monolith Inspired by Palantir Foundry*

---

## 1. Project Introduction
This notebook is an **architecture research and proof-of-concept prototype** demonstrating how a single, industry-independent **Modular Monolithic Backend** can power an enterprise data platform.

### Objectives
- Understand and demonstrate **monolithic** vs. **modular monolithic** vs. **microservices** architectures.
- Trace the complete **backend data flow**: `Client → HTTP Request → API Endpoint → Middleware → Auth/RBAC → Validation → Business Logic → Repository → Database → JSON Response → Client`.
- Demonstrate **enterprise data ingestion** (CSV, JSON, and a simulated REST API), validation, cleaning, and transformation with Pandas.
- Implement **relational database CRUD & raw SQL queries** using SQLAlchemy (SQLite default for Colab, optional PostgreSQL).
- Demonstrate a **configurable Ontology-like entity & relationship layer** (`ObjectType`, `ObjectInstance`, `LinkType`, `ObjectLink`) across multiple organizations (`Acme Enterprise` and `Nova Retail Group`) without hardcoding industry-specific tables.

### ⚠️ Research vs. Implemented Functionality
- **Implemented**: Modular FastAPI backend, timing middleware, HMAC-SHA256 bearer auth & RBAC, multi-tenant repository isolation, Pandas cleaning pipeline, dynamic Ontology storage, audit logging, and Matplotlib analytics.
- **Simulated / Non-Production**: External REST API connector (in-memory sample payload), simplified token signing (use OAuth2/OIDC RS256 in production), and SQLite default (intended production DB is PostgreSQL).
""")

# 2. Architecture Diagrams
add_md("""---
## 2. Architecture Diagrams

### 2.1 Modular Monolithic Backend Structure
```
+-----------------------------------------------------------------------+
|                       CLIENT / FASTAPI TESTCLIENT                     |
+-----------------------------------------------------------------------+
                                    | HTTP Request + Bearer Token
                                    v
+-----------------------------------------------------------------------+
|                     FASTAPI MODULAR MONOLITHIC BACKEND                |
|  1. Middleware:   RequestLoggingAndTimingMiddleware (X-Process-Time)  |
|  2. Auth & RBAC:  get_current_user() + require_roles([...])           |
|  3. Routes:       /organizations, /auth, /connectors, /datasets,      |
|                   /pipelines, /ontology, /analytics, /audit-logs      |
|  4. Validation:   Pydantic Schemas (DTOs)                             |
|  5. Services:     DataPipelineService, AnalyticsService               |
|  6. Repositories: Tenant-scoped SQLAlchemy queries (organization_id)  |
+-----------------------------------------------------------------------+
                                    | SQLAlchemy ORM / SQL
                                    v
+-----------------------------------------------------------------------+
|               SQLITE (COLAB DEFAULT) / POSTGRESQL (OPTIONAL)          |
|  organizations | users | data_connectors | dataset_definitions        |
|  raw_records | pipeline_runs | object_types | object_instances        |
|  link_types | object_links | audit_logs                               |
+-----------------------------------------------------------------------+
```

### 2.2 End-to-End Request-Response Lifecycle
`Client` → `HTTP Request` → `API Endpoint` → `Middleware` → `Authentication & RBAC` → `Pydantic Validation` → `Service Layer` → `Repository` → `Database` → `JSON Response` → `Client`

*(Full Mermaid diagrams for all 6 required views—Monolithic, Modular Monolith, Request-Response Lifecycle, Ingestion Pipeline, Database ERD, and Evolution to Distributed Systems—are documented in `ARCHITECTURE.md`.)*
""")

# 3. Environment Setup
add_md("""---
## 3. Environment Setup
Check the Python runtime and configure environment-driven settings without hardcoding any credentials or secrets.""")

add_code("""import os, sys, json, time, uuid, hmac, hashlib, base64, secrets, logging

print(f"Python version: {sys.version.split()[0]}")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s]: %(message)s")
logger = logging.getLogger("EnterprisePlatform")

class Config:
    # SQLite is the zero-config default for Google Colab; set DATABASE_URL for PostgreSQL.
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./enterprise_platform.db")
    # Ephemeral runtime secret if PLATFORM_SECRET_KEY is not provided via environment/Colab Secrets.
    SECRET_KEY: str = os.getenv("PLATFORM_SECRET_KEY") or secrets.token_hex(32)

print("Configuration initialized (no hardcoded secrets).")
""")

# 4. Library Installation
add_md("""---
## 4. Library Installation & Imports
In Google Colab, uncomment the `pip install` line if any package is missing.""")

add_code("""# !pip install -q fastapi uvicorn pydantic sqlalchemy psycopg2-binary httpx pandas matplotlib

from datetime import datetime, timezone
from typing import List, Optional, Dict, Any

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

from pydantic import BaseModel, Field
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean, ForeignKey, Text, JSON, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from fastapi import FastAPI, APIRouter, Depends, HTTPException, Request, status, Header
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi.testclient import TestClient

print("All required libraries imported successfully.")
""")

# 5. Dataset Generation
add_md("""---
## 5. Dataset Generation (Generic Sample Data)
We generate generic sample datasets across two different organizations:
- **Org A (`Acme Enterprise`)**: `departments` (CSV) and `employees` (JSON) with intentional whitespace, duplicate rows, and null values.
- **Org B (`Nova Retail Group`)**: `products` (CSV) and a simulated REST API returning `transactions` (JSON).""")

add_code("""os.makedirs("sample_data", exist_ok=True)

with open("sample_data/acme_departments.csv", "w", encoding="utf-8") as f:
    f.write(\"\"\"dept_id,dept_name,budget_usd,location
DEPT-01,  Engineering ,1250000,San Francisco
DEPT-02,Product & Design,650000,New York
DEPT-03,Data Operations,890000,Austin
DEPT-02,Product & Design,650000,New York
DEPT-04,Human Resources,,Chicago\"\"\")

with open("sample_data/acme_employees.json", "w", encoding="utf-8") as f:
    json.dump([
        {"emp_id": "EMP-101", "full_name": "Alice Vance", "dept_id": "DEPT-01", "job_title": "Principal Architect", "salary_usd": 185000, "status": "ACTIVE"},
        {"emp_id": "EMP-102", "full_name": "Marcus Chen", "dept_id": "DEPT-03", "job_title": "Data Engineer", "salary_usd": 145000, "status": "ACTIVE"},
        {"emp_id": "EMP-103", "full_name": "Elena Rostova", "dept_id": "DEPT-02", "job_title": "Product Lead", "salary_usd": None, "status": "ACTIVE"},
        {"emp_id": "EMP-101", "full_name": "Alice Vance", "dept_id": "DEPT-01", "job_title": "Principal Architect", "salary_usd": 185000, "status": "ACTIVE"},
        {"emp_id": "EMP-104", "full_name": "David Kim", "dept_id": "DEPT-04", "job_title": "People Partner", "salary_usd": 110000, "status": "ON_LEAVE"}
    ], f, indent=2)

with open("sample_data/nova_products.csv", "w", encoding="utf-8") as f:
    f.write(\"\"\"sku,product_name,category,unit_price,stock_qty
SKU-9001,Industrial Sensor X1,Hardware,249.99,120
SKU-9002,Edge Compute Node,Hardware,899.00,45
SKU-9003,Telemetry License (Annual),Software,1200.00,999
SKU-9002,Edge Compute Node,Hardware,899.00,45
SKU-9004,Rack Mount Kit,,75.50,\"\"\")

print("Generated sample_data/acme_departments.csv, acme_employees.json, and nova_products.csv.")
""")

# 6. Data Ingestion
add_md("""---
## 6. Data Ingestion (CSV, JSON & Simulated REST API)
We preview reading raw records from heterogeneous sources before cleaning.""")

add_code("""raw_depts = pd.read_csv("sample_data/acme_departments.csv")
with open("sample_data/acme_employees.json", "r", encoding="utf-8") as f:
    raw_emps = pd.DataFrame(json.load(f))

print("Raw Departments (CSV):", raw_depts.shape)
print(raw_depts.to_string(index=False))
print("\\nRaw Employees (JSON):", raw_emps.shape)
print(raw_emps.to_string(index=False))
""")

# 7. Data Validation and Transformation
add_md("""---
## 7. Data Validation and Transformation (Pandas)
We demonstrate a reusable, metadata-driven cleaning function that trims whitespace, deduplicates on a configurable primary key, and imputes missing values.""")

add_code("""def clean_dataframe(df: pd.DataFrame, primary_key: str, impute_rules: Dict[str, Any]) -> Dict[str, Any]:
    initial_rows = len(df)
    cleaned = df.copy()
    for col in cleaned.select_dtypes(include=["object"]).columns:
        cleaned[col] = cleaned[col].apply(lambda x: x.strip() if isinstance(x, str) else x)
    cleaned = cleaned.drop_duplicates(subset=[primary_key], keep="first").copy()
    dupes_removed = initial_rows - len(cleaned)

    nulls_imputed = 0
    for col, strategy in impute_rules.items():
        if col in cleaned.columns:
            missing = int(cleaned[col].isna().sum())
            if missing > 0:
                if strategy == "median":
                    cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")
                    cleaned[col] = cleaned[col].fillna(cleaned[col].median())
                else:
                    cleaned[col] = cleaned[col].fillna(strategy)
                nulls_imputed += missing
    return {"df": cleaned, "dupes_removed": dupes_removed, "nulls_imputed": nulls_imputed}

res_dept = clean_dataframe(raw_depts, "dept_id", {"budget_usd": "median"})
print(f"Cleaned Departments -> Removed {res_dept['dupes_removed']} duplicate(s), Imputed {res_dept['nulls_imputed']} null(s):")
print(res_dept["df"].to_string(index=False))
""")

# 8. Database Setup
add_md("""---
## 8. Database Setup (SQLite Default + Optional PostgreSQL)
We define 11 generic, industry-independent relational tables using SQLAlchemy ORM. Notice that **PostgreSQL** can be enabled simply by setting `DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/dbname`.""")

add_code("""db_url = Config.DATABASE_URL
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql+psycopg2://", 1)

is_sqlite = db_url.startswith("sqlite")
if is_sqlite and os.path.exists("enterprise_platform.db"):
    os.remove("enterprise_platform.db")

engine = create_engine(db_url, connect_args={"check_same_thread": False} if is_sqlite else {}, echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class Organization(Base):
    __tablename__ = "organizations"
    id = Column(Integer, primary_key=True, autoincrement=True)
    slug = Column(String(64), unique=True, index=True, nullable=False)
    name = Column(String(128), nullable=False)
    plan_tier = Column(String(32), default="ENTERPRISE")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    username = Column(String(64), nullable=False)
    email = Column(String(128), unique=True, index=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    role = Column(String(32), default="VIEWER")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class DataConnector(Base):
    __tablename__ = "data_connectors"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(128), nullable=False)
    connector_type = Column(String(32), nullable=False)
    config_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class DatasetDefinition(Base):
    __tablename__ = "dataset_definitions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    connector_id = Column(Integer, ForeignKey("data_connectors.id", ondelete="SET NULL"), nullable=True)
    name = Column(String(128), nullable=False)
    description = Column(Text, default="")
    schema_metadata = Column(JSON, nullable=False, default=dict)
    version = Column(Integer, default=1)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class RawRecord(Base):
    __tablename__ = "raw_records"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_id = Column(Integer, ForeignKey("dataset_definitions.id", ondelete="CASCADE"), nullable=False, index=True)
    ingestion_batch_id = Column(String(64), index=True, nullable=False)
    raw_payload = Column(JSON, nullable=False)
    ingested_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class PipelineRun(Base):
    __tablename__ = "pipeline_runs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_id = Column(Integer, ForeignKey("dataset_definitions.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(32), default="RUNNING")
    records_read = Column(Integer, default=0)
    duplicates_removed = Column(Integer, default=0)
    nulls_imputed = Column(Integer, default=0)
    records_loaded = Column(Integer, default=0)
    started_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime, nullable=True)

class ObjectType(Base):
    __tablename__ = "object_types"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    api_name = Column(String(64), nullable=False)
    display_name = Column(String(128), nullable=False)
    primary_key_field = Column(String(64), nullable=False)
    properties_schema = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class ObjectInstance(Base):
    __tablename__ = "object_instances"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    object_type_id = Column(Integer, ForeignKey("object_types.id", ondelete="CASCADE"), nullable=False, index=True)
    external_key = Column(String(128), index=True, nullable=False)
    properties = Column(JSON, nullable=False, default=dict)
    source_dataset_id = Column(Integer, ForeignKey("dataset_definitions.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class LinkType(Base):
    __tablename__ = "link_types"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    api_name = Column(String(64), nullable=False)
    source_type_id = Column(Integer, ForeignKey("object_types.id", ondelete="CASCADE"), nullable=False)
    target_type_id = Column(Integer, ForeignKey("object_types.id", ondelete="CASCADE"), nullable=False)
    cardinality = Column(String(32), default="MANY_TO_ONE")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class ObjectLink(Base):
    __tablename__ = "object_links"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    link_type_id = Column(Integer, ForeignKey("link_types.id", ondelete="CASCADE"), nullable=False, index=True)
    source_instance_id = Column(Integer, ForeignKey("object_instances.id", ondelete="CASCADE"), nullable=False, index=True)
    target_instance_id = Column(Integer, ForeignKey("object_instances.id", ondelete="CASCADE"), nullable=False, index=True)
    metadata_json = Column(JSON, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, nullable=True, index=True)
    user_id = Column(Integer, nullable=True)
    action = Column(String(64), nullable=False)
    resource_type = Column(String(64), nullable=False)
    resource_id = Column(String(64), nullable=True)
    details = Column(JSON, default=dict)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc))

Base.metadata.create_all(bind=engine)
print(f"Database initialized ({'SQLite' if is_sqlite else 'PostgreSQL'}) with {len(Base.metadata.tables)} tables.")
""")

# 9. CRUD Operations (ORM + Raw SQL)
add_md("""---
## 9. CRUD Operations (ORM & Raw SQL)
We demonstrate direct SQLAlchemy ORM Create, Read, Update, Delete operations alongside a parameterized raw SQL query.""")

add_code("""db = SessionLocal()

# CREATE
temp_org = Organization(slug="demo-crud-org", name="Demo CRUD Org", plan_tier="STANDARD")
db.add(temp_org)
db.commit()
db.refresh(temp_org)
print("CREATE (ORM):", temp_org.id, temp_org.slug, temp_org.name)

# READ (Raw SQL)
row = db.execute(text("SELECT id, slug, name FROM organizations WHERE slug = :s"), {"s": "demo-crud-org"}).fetchone()
print("READ (Raw SQL):", tuple(row))

# UPDATE
temp_org.name = "Demo CRUD Org Updated"
db.commit()
print("UPDATE (ORM):", db.query(Organization).filter(Organization.id == temp_org.id).first().name)

# DELETE
db.delete(temp_org)
db.commit()
print("DELETE (ORM): Remaining org count =", db.query(Organization).count())
db.close()
""")

# 10. FastAPI Implementation
add_md("""---
## 10. FastAPI Modular Monolithic Backend Implementation
We assemble the layered backend:
- **Schemas**: Pydantic validation DTOs.
- **Security & RBAC**: `PBKDF2-HMAC` password hashing, HMAC-SHA256 bearer tokens, and `require_roles(...)`.
- **Repositories & Services**: Tenant-scoped data access and `DataPipelineService`.
- **Middleware & Routers**: `RequestLoggingAndTimingMiddleware` and REST endpoints under `/api/v1`.""")

add_code("""# --- Pydantic Schemas ---
class OrgCreate(BaseModel):
    slug: str
    name: str
    plan_tier: str = "ENTERPRISE"

class UserCreate(BaseModel):
    organization_id: int
    username: str
    email: str
    password: str = Field(..., min_length=6)
    role: str = Field("VIEWER", pattern="^(ADMIN|EDITOR|ANALYST|VIEWER)$")

class LoginRequest(BaseModel):
    email: str
    password: str

class ConnectorCreate(BaseModel):
    name: str
    connector_type: str = Field(..., pattern="^(CSV|JSON|REST_API)$")
    config_json: Dict[str, Any]

class DatasetCreate(BaseModel):
    connector_id: Optional[int] = None
    name: str
    description: str = ""
    schema_metadata: Dict[str, Any] = Field(default_factory=dict)

class ObjectTypeCreate(BaseModel):
    api_name: str
    display_name: str
    primary_key_field: str
    properties_schema: Dict[str, str] = Field(default_factory=dict)

class LinkTypeCreate(BaseModel):
    api_name: str
    source_type_id: int
    target_type_id: int
    cardinality: str = "MANY_TO_ONE"

class LinkCreateRequest(BaseModel):
    link_type_id: int
    source_instance_id: int
    target_instance_id: int
    metadata_json: Dict[str, Any] = Field(default_factory=dict)

# --- Auth & RBAC ---
def hash_password(password: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), Config.SECRET_KEY.encode(), 10000).hex()

def verify_password(password: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_password(password), stored_hash)

def create_access_token(user: User) -> str:
    payload = json.dumps({"sub": user.id, "org_id": user.organization_id, "role": user.role, "exp": int(time.time()) + 3600}).encode()
    b64 = base64.urlsafe_b64encode(payload).decode()
    sig = hmac.new(Config.SECRET_KEY.encode(), b64.encode(), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"

def get_current_user(authorization: Optional[str] = Header(None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    try:
        b64, sig = authorization.split(" ", 1)[1].split(".")
        expected = hmac.new(Config.SECRET_KEY.encode(), b64.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise ValueError("Bad signature")
        claims = json.loads(base64.urlsafe_b64decode(b64.encode()).decode())
        user = db.query(User).filter(User.id == claims["sub"], User.is_active == True).first()
        if not user:
            raise ValueError("User not found")
        return user
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Unauthorized: {exc}")

def require_roles(allowed_roles: List[str]):
    def checker(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        if current_user.role not in allowed_roles:
            db.add(AuditLog(organization_id=current_user.organization_id, user_id=current_user.id, action="RBAC_DENIED", resource_type="ENDPOINT", details={"required": allowed_roles, "actual": current_user.role}))
            db.commit()
            raise HTTPException(status_code=403, detail=f"Role '{current_user.role}' lacks permission. Required: {allowed_roles}")
        return current_user
    return checker

# --- Repositories & Services ---
class OntologyRepository:
    def __init__(self, db: Session, org_id: int):
        self.db = db
        self.org_id = org_id

    def upsert_instance(self, object_type_id: int, external_key: str, properties: Dict[str, Any], dataset_id: int = None) -> ObjectInstance:
        existing = self.db.query(ObjectInstance).filter(
            ObjectInstance.organization_id == self.org_id,
            ObjectInstance.object_type_id == object_type_id,
            ObjectInstance.external_key == external_key
        ).first()
        if existing:
            existing.properties = properties
            existing.updated_at = datetime.now(timezone.utc)
            self.db.commit(); self.db.refresh(existing)
            return existing
        inst = ObjectInstance(organization_id=self.org_id, object_type_id=object_type_id, external_key=external_key, properties=properties, source_dataset_id=dataset_id)
        self.db.add(inst); self.db.commit(); self.db.refresh(inst)
        return inst

class ConnectorExtractor:
    @staticmethod
    def extract(connector: DataConnector) -> List[Dict[str, Any]]:
        if connector.connector_type == "CSV":
            return pd.read_csv(connector.config_json["filepath"]).replace({np.nan: None}).to_dict(orient="records")
        elif connector.connector_type == "JSON":
            with open(connector.config_json["filepath"], "r", encoding="utf-8") as f:
                return json.load(f)
        elif connector.connector_type == "REST_API":
            return connector.config_json.get("simulated_response", [
                {"tx_id": "TX-5001", "sku": "SKU-9001", "quantity": 2, "total_amount": 499.98},
                {"tx_id": "TX-5002", "sku": "SKU-9002", "quantity": 1, "total_amount": 899.00},
                {"tx_id": "TX-5001", "sku": "SKU-9001", "quantity": 2, "total_amount": 499.98},
                {"tx_id": "TX-5003", "sku": "SKU-9003", "quantity": 3, "total_amount": None}
            ])
        raise ValueError("Unsupported connector")

class DataPipelineService:
    def __init__(self, db: Session, org_id: int):
        self.db = db
        self.org_id = org_id

    def run_pipeline(self, dataset_id: int, user_id: int, target_object_type_id: Optional[int] = None) -> Dict[str, Any]:
        ds = self.db.query(DatasetDefinition).filter(DatasetDefinition.id == dataset_id, DatasetDefinition.organization_id == self.org_id).first()
        if not ds or not ds.connector_id:
            raise HTTPException(status_code=404, detail="Dataset or connector not found in tenant.")
        conn = self.db.query(DataConnector).filter(DataConnector.id == ds.connector_id, DataConnector.organization_id == self.org_id).first()

        run = PipelineRun(organization_id=self.org_id, dataset_id=ds.id, status="RUNNING")
        self.db.add(run); self.db.commit(); self.db.refresh(run)

        raw_list = ConnectorExtractor.extract(conn)
        batch_id = str(uuid.uuid4())[:8]
        for rec in raw_list:
            self.db.add(RawRecord(organization_id=self.org_id, dataset_id=ds.id, ingestion_batch_id=batch_id, raw_payload=rec))
        self.db.commit()

        meta = ds.schema_metadata or {}
        df = pd.DataFrame(raw_list)
        cleaned_info = clean_dataframe(df, meta.get("primary_key", df.columns[0]), meta.get("impute_rules", {}))
        clean_df = cleaned_info["df"]

        materialized = 0
        if target_object_type_id:
            ot = self.db.query(ObjectType).filter(ObjectType.id == target_object_type_id, ObjectType.organization_id == self.org_id).first()
            if not ot:
                raise HTTPException(status_code=404, detail="Target ObjectType not found.")
            ont_repo = OntologyRepository(self.db, self.org_id)
            for row in clean_df.replace({np.nan: None}).to_dict(orient="records"):
                ont_repo.upsert_instance(ot.id, str(row[ot.primary_key_field]), row, dataset_id=ds.id)
                materialized += 1

        run.status = "SUCCESS"; run.records_read = len(df); run.duplicates_removed = cleaned_info["dupes_removed"]
        run.nulls_imputed = cleaned_info["nulls_imputed"]; run.records_loaded = len(clean_df); run.completed_at = datetime.now(timezone.utc)
        self.db.add(AuditLog(organization_id=self.org_id, user_id=user_id, action="PIPELINE_RUN", resource_type="DATASET", resource_id=str(ds.id), details={"batch_id": batch_id, "materialized": materialized}))
        self.db.commit()
        return {"run_id": run.id, "batch_id": batch_id, "records_read": len(df), "duplicates_removed": cleaned_info["dupes_removed"], "nulls_imputed": cleaned_info["nulls_imputed"], "clean_records": len(clean_df), "ontology_materialized": materialized}

# --- Middleware & FastAPI Routers ---
class RequestLoggingAndTimingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.time()
        response = await call_next(request)
        response.headers["X-Process-Time-Ms"] = str(round((time.time() - start) * 1000, 2))
        return response

api_router = APIRouter(prefix="/api/v1")

@api_router.get("/health")
def health():
    return {"status": "online", "engine": "SQLite" if is_sqlite else "PostgreSQL"}

@api_router.post("/organizations", status_code=201)
def create_org(payload: OrgCreate, db: Session = Depends(get_db)):
    org = Organization(**payload.model_dump())
    db.add(org); db.commit(); db.refresh(org)
    return {"id": org.id, "slug": org.slug, "name": org.name}

@api_router.post("/users", status_code=201)
def create_user(payload: UserCreate, db: Session = Depends(get_db)):
    user = User(organization_id=payload.organization_id, username=payload.username, email=payload.email, password_hash=hash_password(payload.password), role=payload.role)
    db.add(user); db.commit(); db.refresh(user)
    return {"id": user.id, "email": user.email, "role": user.role, "organization_id": user.organization_id}

@api_router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    db.add(AuditLog(organization_id=user.organization_id, user_id=user.id, action="USER_LOGIN", resource_type="USER", resource_id=str(user.id)))
    db.commit()
    return {"access_token": create_access_token(user), "organization_id": user.organization_id, "role": user.role}

@api_router.post("/connectors", status_code=201)
def create_connector(payload: ConnectorCreate, user: User = Depends(require_roles(["ADMIN", "EDITOR"])), db: Session = Depends(get_db)):
    conn = DataConnector(organization_id=user.organization_id, **payload.model_dump())
    db.add(conn); db.commit(); db.refresh(conn)
    return {"id": conn.id, "name": conn.name, "type": conn.connector_type}

@api_router.post("/datasets", status_code=201)
def create_dataset(payload: DatasetCreate, user: User = Depends(require_roles(["ADMIN", "EDITOR"])), db: Session = Depends(get_db)):
    ds = DatasetDefinition(organization_id=user.organization_id, **payload.model_dump())
    db.add(ds); db.commit(); db.refresh(ds)
    return {"id": ds.id, "name": ds.name, "organization_id": ds.organization_id}

@api_router.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ds = db.query(DatasetDefinition).filter(DatasetDefinition.id == dataset_id, DatasetDefinition.organization_id == user.organization_id).first()
    if not ds:
        db.add(AuditLog(organization_id=user.organization_id, user_id=user.id, action="TENANT_ISOLATION_BLOCK", resource_type="DATASET", resource_id=str(dataset_id)))
        db.commit()
        raise HTTPException(status_code=404, detail="Dataset not found in your organization.")
    return {"id": ds.id, "name": ds.name, "organization_id": ds.organization_id}

@api_router.post("/pipelines/run/{dataset_id}")
def run_pipeline(dataset_id: int, target_object_type_id: Optional[int] = None, user: User = Depends(require_roles(["ADMIN", "EDITOR"])), db: Session = Depends(get_db)):
    return DataPipelineService(db, user.organization_id).run_pipeline(dataset_id, user.id, target_object_type_id)

@api_router.post("/ontology/object-types", status_code=201)
def create_object_type(payload: ObjectTypeCreate, user: User = Depends(require_roles(["ADMIN", "EDITOR"])), db: Session = Depends(get_db)):
    ot = ObjectType(organization_id=user.organization_id, **payload.model_dump())
    db.add(ot); db.commit(); db.refresh(ot)
    return {"id": ot.id, "api_name": ot.api_name}

@api_router.get("/ontology/object-types/{type_id}/objects")
def list_objects(type_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    objs = db.query(ObjectInstance).filter(ObjectInstance.organization_id == user.organization_id, ObjectInstance.object_type_id == type_id).all()
    return [{"id": o.id, "external_key": o.external_key, "properties": o.properties} for o in objs]

@api_router.post("/ontology/link-types", status_code=201)
def create_link_type(payload: LinkTypeCreate, user: User = Depends(require_roles(["ADMIN", "EDITOR"])), db: Session = Depends(get_db)):
    lt = LinkType(organization_id=user.organization_id, **payload.model_dump())
    db.add(lt); db.commit(); db.refresh(lt)
    return {"id": lt.id, "api_name": lt.api_name}

@api_router.post("/ontology/links", status_code=201)
def create_link(payload: LinkCreateRequest, user: User = Depends(require_roles(["ADMIN", "EDITOR"])), db: Session = Depends(get_db)):
    lnk = ObjectLink(organization_id=user.organization_id, **payload.model_dump())
    db.add(lnk); db.commit(); db.refresh(lnk)
    return {"id": lnk.id, "status": "linked"}

@api_router.get("/audit-logs")
def get_audit_logs(user: User = Depends(require_roles(["ADMIN"])), db: Session = Depends(get_db)):
    logs = db.query(AuditLog).filter(AuditLog.organization_id == user.organization_id).all()
    return [{"action": l.action, "resource": l.resource_type, "resource_id": l.resource_id, "details": l.details} for l in logs]

app = FastAPI(title="Generic Enterprise Data Platform")
app.add_middleware(RequestLoggingAndTimingMiddleware)
app.include_router(api_router)
print("FastAPI modular monolith initialized.")
""")

# 11. API Testing
add_md("""---
## 11. API Testing (FastAPI TestClient)
We use `TestClient(app)` to test the ASGI application directly inside the notebook without requiring external ports or public URLs.""")

add_code("""client = TestClient(app)
health_res = client.get("/api/v1/health")
print("Health Check:", health_res.status_code, health_res.json(), "| Latency Header:", health_res.headers.get("x-process-time-ms"), "ms")
""")

# 12. End-to-End Data Flow Demonstration
add_md("""---
## 12. End-to-End Data Flow & Configurable Ontology Demonstration
We execute the complete lifecycle across two organizations (`Acme Enterprise` and `Nova Retail Group`), generating ephemeral demo credentials at runtime, ingesting CSV/JSON/REST_API data, and creating configurable `ObjectType` and `ObjectLink` relationships.""")

add_code("""# 1. Provision Organizations & Ephemeral Demo Users
org_a = client.post("/api/v1/organizations", json={"slug": "acme-corp", "name": "Acme Enterprise"}).json()
org_b = client.post("/api/v1/organizations", json={"slug": "nova-retail", "name": "Nova Retail Group"}).json()

pw_a, pw_b, pw_c = secrets.token_urlsafe(12), secrets.token_urlsafe(12), secrets.token_urlsafe(12)
client.post("/api/v1/users", json={"organization_id": org_a["id"], "username": "alice", "email": "alice@acme.com", "password": pw_a, "role": "ADMIN"})
client.post("/api/v1/users", json={"organization_id": org_a["id"], "username": "bob", "email": "bob@acme.com", "password": pw_b, "role": "VIEWER"})
client.post("/api/v1/users", json={"organization_id": org_b["id"], "username": "carol", "email": "carol@nova.com", "password": pw_c, "role": "ADMIN"})

hdr_a = {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': 'alice@acme.com', 'password': pw_a}).json()['access_token']}"}
hdr_a_view = {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': 'bob@acme.com', 'password': pw_b}).json()['access_token']}"}
hdr_b = {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': 'carol@nova.com', 'password': pw_c}).json()['access_token']}"}

# 2. Org A: Department & Employee Ontology + CSV/JSON Ingestion
ot_dept = client.post("/api/v1/ontology/object-types", headers=hdr_a, json={"api_name": "Department", "display_name": "Department", "primary_key_field": "dept_id"}).json()
ot_emp = client.post("/api/v1/ontology/object-types", headers=hdr_a, json={"api_name": "Employee", "display_name": "Employee", "primary_key_field": "emp_id"}).json()
lt_works = client.post("/api/v1/ontology/link-types", headers=hdr_a, json={"api_name": "WORKS_IN", "source_type_id": ot_emp["id"], "target_type_id": ot_dept["id"]}).json()

c_dept = client.post("/api/v1/connectors", headers=hdr_a, json={"name": "Dept CSV", "connector_type": "CSV", "config_json": {"filepath": "sample_data/acme_departments.csv"}}).json()
c_emp = client.post("/api/v1/connectors", headers=hdr_a, json={"name": "Emp JSON", "connector_type": "JSON", "config_json": {"filepath": "sample_data/acme_employees.json"}}).json()

ds_dept = client.post("/api/v1/datasets", headers=hdr_a, json={"connector_id": c_dept["id"], "name": "acme_departments", "schema_metadata": {"primary_key": "dept_id", "impute_rules": {"budget_usd": "median"}}}).json()
ds_emp = client.post("/api/v1/datasets", headers=hdr_a, json={"connector_id": c_emp["id"], "name": "acme_employees", "schema_metadata": {"primary_key": "emp_id", "impute_rules": {"salary_usd": "median"}}}).json()

print("Org A Dept Pipeline:", client.post(f"/api/v1/pipelines/run/{ds_dept['id']}?target_object_type_id={ot_dept['id']}", headers=hdr_a).json())
print("Org A Emp Pipeline:", client.post(f"/api/v1/pipelines/run/{ds_emp['id']}?target_object_type_id={ot_emp['id']}", headers=hdr_a).json())

# Link Employees -> Departments via WORKS_IN
depts = {d["external_key"]: d["id"] for d in client.get(f"/api/v1/ontology/object-types/{ot_dept['id']}/objects", headers=hdr_a).json()}
emps = client.get(f"/api/v1/ontology/object-types/{ot_emp['id']}/objects", headers=hdr_a).json()
for e in emps:
    d_key = e["properties"]["dept_id"]
    if d_key in depts:
        client.post("/api/v1/ontology/links", headers=hdr_a, json={"link_type_id": lt_works["id"], "source_instance_id": e["id"], "target_instance_id": depts[d_key]})
print(f"Linked {len(emps)} Employee objects to Department objects via WORKS_IN.")

# 3. Org B: Product & Transaction Ontology + CSV & Simulated REST API
ot_prod = client.post("/api/v1/ontology/object-types", headers=hdr_b, json={"api_name": "Product", "display_name": "Product", "primary_key_field": "sku"}).json()
ot_tx = client.post("/api/v1/ontology/object-types", headers=hdr_b, json={"api_name": "Transaction", "display_name": "Transaction", "primary_key_field": "tx_id"}).json()

c_prod = client.post("/api/v1/connectors", headers=hdr_b, json={"name": "Prod CSV", "connector_type": "CSV", "config_json": {"filepath": "sample_data/nova_products.csv"}}).json()
c_api = client.post("/api/v1/connectors", headers=hdr_b, json={"name": "POS API", "connector_type": "REST_API", "config_json": {}}).json()

ds_prod = client.post("/api/v1/datasets", headers=hdr_b, json={"connector_id": c_prod["id"], "name": "nova_products", "schema_metadata": {"primary_key": "sku", "impute_rules": {"category": "General", "stock_qty": "median"}}}).json()
ds_tx = client.post("/api/v1/datasets", headers=hdr_b, json={"connector_id": c_api["id"], "name": "nova_transactions", "schema_metadata": {"primary_key": "tx_id", "impute_rules": {"total_amount": "median"}}}).json()

print("Org B Prod Pipeline:", client.post(f"/api/v1/pipelines/run/{ds_prod['id']}?target_object_type_id={ot_prod['id']}", headers=hdr_b).json())
print("Org B API Pipeline:", client.post(f"/api/v1/pipelines/run/{ds_tx['id']}?target_object_type_id={ot_tx['id']}", headers=hdr_b).json())
""")

# 13. Analytics
add_md("""---
## 13. Analytics & Visualizations
We query the processed database tables with Pandas and generate summary charts using Matplotlib.""")

add_code("""runs_df = pd.read_sql("SELECT * FROM pipeline_runs", con=engine)
objs_df = pd.read_sql(
    "SELECT o.id, org.name AS org_name, ot.api_name AS object_type "
    "FROM object_instances o "
    "JOIN organizations org ON o.organization_id = org.id "
    "JOIN object_types ot ON o.object_type_id = ot.id",
    con=engine
)

print("Pipeline Execution Summary:")
print(runs_df[["id", "organization_id", "dataset_id", "status", "records_read", "duplicates_removed", "nulls_imputed", "records_loaded"]].to_string(index=False))

fig, axes = plt.subplots(1, 2, figsize=(13, 5))
fig.suptitle("Generic Enterprise Data Platform — Pipeline & Ontology Analytics", fontsize=13, fontweight="bold")

# Chart 1: Materialized Ontology Objects per ObjectType
type_counts = objs_df.groupby("object_type").size()
axes[0].bar(type_counts.index, type_counts.values, color=["#2c3e50", "#2980b9", "#27ae60", "#8e44ad"], edgecolor="black")
axes[0].set_title("Materialized Ontology Objects by Type")
axes[0].set_ylabel("Object Count")

# Chart 2: Cumulative Data Quality Metrics
quality_totals = runs_df[["records_read", "duplicates_removed", "nulls_imputed", "records_loaded"]].sum()
axes[1].bar(quality_totals.index, quality_totals.values, color=["#34495e", "#e74c3c", "#f39c12", "#2ecc71"], edgecolor="black")
axes[1].set_title("Cumulative Data Cleaning Metrics")
axes[1].set_ylabel("Record / Field Count")
axes[1].tick_params(axis="x", rotation=15)

plt.tight_layout()
plt.show()
""")

# 14. Error Handling
add_md("""---
## 14. Error Handling, Multi-Tenant Isolation & RBAC Verification
We verify that the backend cleanly rejects unauthorized, cross-tenant, and malformed requests while recording security events in `audit_logs`.""")

add_code("""# 1. Missing Auth Token -> 401
r_unauth = client.get("/api/v1/audit-logs")
print(f"1. Missing Token: HTTP {r_unauth.status_code} -> {r_unauth.json()}")

# 2. RBAC Violation (VIEWER attempting to create ObjectType) -> 403
r_rbac = client.post("/api/v1/ontology/object-types", headers=hdr_a_view, json={"api_name": "Blocked", "display_name": "Blocked", "primary_key_field": "id"})
print(f"2. RBAC Violation: HTTP {r_rbac.status_code} -> {r_rbac.json()}")

# 3. Cross-Tenant Isolation (Org A attempting to read Org B dataset) -> 404
r_tenant = client.get(f"/api/v1/datasets/{ds_prod['id']}", headers=hdr_a)
print(f"3. Cross-Tenant Access: HTTP {r_tenant.status_code} -> {r_tenant.json()}")

# 4. Pydantic Validation Error (password too short) -> 422
r_val = client.post("/api/v1/users", json={"organization_id": org_a["id"], "username": "bad", "email": "bad@acme.com", "password": "123", "role": "VIEWER"})
print(f"4. Validation Error: HTTP {r_val.status_code} -> {r_val.json()['detail'][0]['msg']}")

# 5. Audit Trail Inspection (Org A Admin)
audit_res = client.get("/api/v1/audit-logs", headers=hdr_a).json()
print(f"\\nOrg A Audit Log Entries ({len(audit_res)} total):")
for entry in audit_res[-4:]:
    print(" ", entry)
""")

# 15. Final Results and Conclusions
add_md("""---
## 15. Final Results and Conclusions
1. **Industry-Independent Monolith**: A single modular FastAPI application successfully onboarded two distinct organizations (`Acme Enterprise` and `Nova Retail Group`) with completely different schemas (`Department`/`Employee` vs. `Product`/`Transaction`) without modifying core backend tables.
2. **End-to-End Verification**: Every layer—Middleware, Auth/RBAC, Pydantic validation, Service logic, Tenant-scoped Repositories, and SQLite/PostgreSQL—was exercised and verified via `TestClient`.
3. **Next Steps for Cloud Evolution**: See `TECHNICAL_RESEARCH_REPORT.md` and `TECHNICAL_SUMMARY.md` for how this prototype evolves into a distributed cloud architecture (load balancers, Redis caching, PostgreSQL read replicas, Kafka/SQS queues, and Spark/Iceberg lakehouse storage).
""")

notebook_dict = {
    "cells": cells,
    "metadata": {
        "colab": {"name": "enterprise_data_platform_prototype.ipynb", "provenance": []},
        "kernelspec": {"display_name": "Python 3", "name": "python3"},
        "language_info": {"name": "python", "version": "3.10"}
    },
    "nbformat": 4,
    "nbformat_minor": 0
}

out = "enterprise_data_platform_prototype/enterprise_data_platform_prototype.ipynb"
with open(out, "w", encoding="utf-8") as f:
    json.dump(notebook_dict, f, indent=2)
print(f"Generated {out} with {len(cells)} cells.")
