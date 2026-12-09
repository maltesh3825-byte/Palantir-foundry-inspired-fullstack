"""
Generic, Industry-Independent Enterprise Data Platform Prototype
Inspired by the Architectural Concepts of Palantir Foundry

Modules Implemented:
1. Organization & Multi-Tenant Management
2. User Authentication & Role-Based Access Control (RBAC)
3. Generic Data Connectors (CSV, JSON, Simulated REST API)
4. Data Ingestion & Raw Data Storage
5. Data Validation, Cleaning & Transformation (Pandas)
6. Configurable Datasets & Metadata Management
7. Ontology-Like Entity Layer (Configurable ObjectTypes, Instances, LinkTypes, Links)
8. Analytics & Reporting
9. Modular Monolithic FastAPI Backend APIs
10. Logging, Error Handling & Audit Trails

Simulation vs. Working Functionality Note:
- Working: Multi-tenant DB isolation, RBAC enforcement, SQLAlchemy ORM, Pandas cleaning,
  dynamic Ontology mapping, Audit logging, FastAPI TestClient ASGI execution.
- Simulated: External REST API connector (returns in-memory sample transactions),
  HMAC-SHA256 session tokens (simplified for Colab; use OAuth2/JWT RS256 in production),
  SQLite fallback when PostgreSQL DATABASE_URL is not configured.
"""

import os
import sys
import json
import time
import uuid
import hmac
import hashlib
import base64
import secrets
import logging
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any

import pandas as pd
import numpy as np
from pydantic import BaseModel, Field
from sqlalchemy import (
    create_engine, Column, Integer, String, Float, DateTime, Boolean, ForeignKey, Text, JSON
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship, Session
from fastapi import FastAPI, APIRouter, Depends, HTTPException, Request, status, Header
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi.testclient import TestClient

# ==============================================================================
# MODULE 10 (PART A): LOGGING & CONFIGURATION
# ==============================================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s]: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("EnterpriseDataPlatform")


class Config:
    """Centralized configuration via environment variables or runtime-generated ephemeral secret."""
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./enterprise_platform.db")
    SECRET_KEY: str = os.getenv("PLATFORM_SECRET_KEY") or secrets.token_hex(32)
    ENV: str = os.getenv("APP_ENV", "colab-prototype")


db_url = Config.DATABASE_URL
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql+psycopg2://", 1)

is_sqlite = db_url.startswith("sqlite")
engine_args = {"check_same_thread": False} if is_sqlite else {}

engine = create_engine(db_url, connect_args=engine_args, echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """Yields an isolated SQLAlchemy session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ==============================================================================
# GENERIC RELATIONAL DATABASE MODELS (INDUSTRY-INDEPENDENT)
# ==============================================================================
class Organization(Base):
    """Module 1: Multi-tenant organization boundary."""
    __tablename__ = "organizations"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    slug = Column(String(64), unique=True, index=True, nullable=False)
    name = Column(String(128), nullable=False)
    plan_tier = Column(String(32), default="ENTERPRISE")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class User(Base):
    """Module 2: Tenant-scoped user with RBAC role."""
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    username = Column(String(64), nullable=False)
    email = Column(String(128), unique=True, index=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    role = Column(String(32), default="VIEWER")  # ADMIN, EDITOR, ANALYST, VIEWER
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    organization = relationship("Organization")


class DataConnector(Base):
    """Module 3: Generic external data source connector (CSV, JSON, REST_API)."""
    __tablename__ = "data_connectors"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(128), nullable=False)
    connector_type = Column(String(32), nullable=False)  # CSV, JSON, REST_API
    config_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class DatasetDefinition(Base):
    """Module 6: Configurable dataset & metadata catalog."""
    __tablename__ = "dataset_definitions"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    connector_id = Column(Integer, ForeignKey("data_connectors.id", ondelete="SET NULL"), nullable=True)
    name = Column(String(128), nullable=False)
    description = Column(Text, default="")
    schema_metadata = Column(JSON, nullable=False, default=dict)  # primary_key, cleaning_rules, columns
    version = Column(Integer, default=1)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class RawRecord(Base):
    """Module 4: Immutable raw data staging zone."""
    __tablename__ = "raw_records"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_id = Column(Integer, ForeignKey("dataset_definitions.id", ondelete="CASCADE"), nullable=False, index=True)
    ingestion_batch_id = Column(String(64), index=True, nullable=False)
    raw_payload = Column(JSON, nullable=False)
    ingested_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class PipelineRun(Base):
    """Module 5: Execution & lineage tracking for data transformation runs."""
    __tablename__ = "pipeline_runs"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_id = Column(Integer, ForeignKey("dataset_definitions.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(32), default="RUNNING")  # RUNNING, SUCCESS, FAILED
    records_read = Column(Integer, default=0)
    duplicates_removed = Column(Integer, default=0)
    nulls_imputed = Column(Integer, default=0)
    records_loaded = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime, nullable=True)


class ObjectType(Base):
    """Module 7: Ontology schema definition for configurable business entities."""
    __tablename__ = "object_types"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    api_name = Column(String(64), nullable=False)  # e.g., Employee, Department, Product
    display_name = Column(String(128), nullable=False)
    primary_key_field = Column(String(64), nullable=False)
    properties_schema = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class ObjectInstance(Base):
    """Module 7: Ontology entity instance storing dynamic properties per tenant."""
    __tablename__ = "object_instances"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    object_type_id = Column(Integer, ForeignKey("object_types.id", ondelete="CASCADE"), nullable=False, index=True)
    external_key = Column(String(128), index=True, nullable=False)
    properties = Column(JSON, nullable=False, default=dict)
    source_dataset_id = Column(Integer, ForeignKey("dataset_definitions.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class LinkType(Base):
    """Module 7: Ontology relationship definition between two ObjectTypes."""
    __tablename__ = "link_types"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    api_name = Column(String(64), nullable=False)  # e.g., WORKS_IN, CONTAINS_PRODUCT
    source_type_id = Column(Integer, ForeignKey("object_types.id", ondelete="CASCADE"), nullable=False)
    target_type_id = Column(Integer, ForeignKey("object_types.id", ondelete="CASCADE"), nullable=False)
    cardinality = Column(String(32), default="MANY_TO_ONE")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class ObjectLink(Base):
    """Module 7: Concrete directional relationship between two ObjectInstances."""
    __tablename__ = "object_links"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    link_type_id = Column(Integer, ForeignKey("link_types.id", ondelete="CASCADE"), nullable=False, index=True)
    source_instance_id = Column(Integer, ForeignKey("object_instances.id", ondelete="CASCADE"), nullable=False, index=True)
    target_instance_id = Column(Integer, ForeignKey("object_instances.id", ondelete="CASCADE"), nullable=False, index=True)
    metadata_json = Column(JSON, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class AuditLog(Base):
    """Module 10: Immutable security and operational audit trail."""
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    organization_id = Column(Integer, nullable=True, index=True)
    user_id = Column(Integer, nullable=True)
    action = Column(String(64), nullable=False)
    resource_type = Column(String(64), nullable=False)
    resource_id = Column(String(64), nullable=True)
    details = Column(JSON, default=dict)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc))


def init_database():
    Base.metadata.create_all(bind=engine)
    logger.info("Generic Enterprise Platform schema initialized.")


# ==============================================================================
# PYDANTIC SCHEMAS (DATA VALIDATION & SERIALIZATION)
# ==============================================================================
class OrgCreate(BaseModel):
    slug: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=128)
    plan_tier: str = "ENTERPRISE"

class OrgResponse(OrgCreate):
    id: int
    is_active: bool
    created_at: datetime
    class Config:
        from_attributes = True

class UserCreate(BaseModel):
    organization_id: int
    username: str
    email: str
    password: str = Field(..., min_length=6)
    role: str = Field("VIEWER", pattern="^(ADMIN|EDITOR|ANALYST|VIEWER)$")

class UserResponse(BaseModel):
    id: int
    organization_id: int
    username: str
    email: str
    role: str
    is_active: bool
    class Config:
        from_attributes = True

class LoginRequest(BaseModel):
    email: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    organization_id: int
    role: str

class ConnectorCreate(BaseModel):
    name: str
    connector_type: str = Field(..., pattern="^(CSV|JSON|REST_API)$")
    config_json: Dict[str, Any]

class ConnectorResponse(ConnectorCreate):
    id: int
    organization_id: int
    created_at: datetime
    class Config:
        from_attributes = True

class DatasetCreate(BaseModel):
    connector_id: Optional[int] = None
    name: str
    description: str = ""
    schema_metadata: Dict[str, Any] = Field(default_factory=dict)

class DatasetResponse(DatasetCreate):
    id: int
    organization_id: int
    version: int
    created_at: datetime
    class Config:
        from_attributes = True

class ObjectTypeCreate(BaseModel):
    api_name: str
    display_name: str
    primary_key_field: str
    properties_schema: Dict[str, str] = Field(default_factory=dict)

class ObjectTypeResponse(ObjectTypeCreate):
    id: int
    organization_id: int
    class Config:
        from_attributes = True

class ObjectInstanceResponse(BaseModel):
    id: int
    organization_id: int
    object_type_id: int
    external_key: str
    properties: Dict[str, Any]
    source_dataset_id: Optional[int] = None
    class Config:
        from_attributes = True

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


# ==============================================================================
# MODULE 2: AUTHENTICATION & RBAC SECURITY HELPERS
# ==============================================================================
def hash_password(password: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), Config.SECRET_KEY.encode(), 10000).hex()

def verify_password(password: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_password(password), stored_hash)

def create_access_token(user: User) -> str:
    """Simplified HMAC-SHA256 signed token for Colab prototype (use PyJWT/OAuth2 in prod)."""
    payload = json.dumps({
        "sub": user.id,
        "org_id": user.organization_id,
        "role": user.role,
        "exp": int(time.time()) + 3600
    }).encode()
    b64_payload = base64.urlsafe_b64encode(payload).decode()
    sig = hmac.new(Config.SECRET_KEY.encode(), b64_payload.encode(), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"

def decode_access_token(token: str) -> Dict[str, Any]:
    try:
        b64_payload, sig = token.split(".")
        expected_sig = hmac.new(Config.SECRET_KEY.encode(), b64_payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            raise ValueError("Invalid signature")
        data = json.loads(base64.urlsafe_b64decode(b64_payload.encode()).decode())
        if data.get("exp", 0) < time.time():
            raise ValueError("Token expired")
        return data
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token: {exc}")

def get_current_user(authorization: Optional[str] = Header(None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Bearer token")
    token = authorization.split(" ", 1)[1]
    claims = decode_access_token(token)
    user = db.query(User).filter(User.id == claims["sub"], User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    return user

def require_roles(allowed_roles: List[str]):
    """RBAC dependency factory enforcing role-based access control."""
    def role_checker(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        if current_user.role not in allowed_roles:
            db.add(AuditLog(
                organization_id=current_user.organization_id,
                user_id=current_user.id,
                action="RBAC_DENIED",
                resource_type="ENDPOINT",
                details={"required": allowed_roles, "actual": current_user.role}
            ))
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' lacks permission. Required: {allowed_roles}"
            )
        return current_user
    return role_checker


# ==============================================================================
# REPOSITORY LAYER (TENANT-ISOLATED DATA ACCESS)
# ==============================================================================
class AuditRepository:
    def __init__(self, db: Session):
        self.db = db

    def log(self, org_id: Optional[int], user_id: Optional[int], action: str, resource_type: str, resource_id: str = None, details: Dict = None):
        entry = AuditLog(
            organization_id=org_id,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id else None,
            details=details or {}
        )
        self.db.add(entry)
        self.db.commit()

class TenantScopedRepository:
    """Base repository enforcing strict multi-tenant organization_id isolation."""
    def __init__(self, db: Session, organization_id: int):
        self.db = db
        self.org_id = organization_id

class DatasetRepository(TenantScopedRepository):
    def create(self, data: DatasetCreate) -> DatasetDefinition:
        ds = DatasetDefinition(organization_id=self.org_id, **data.model_dump())
        self.db.add(ds)
        self.db.commit()
        self.db.refresh(ds)
        return ds

    def get_by_id(self, dataset_id: int) -> Optional[DatasetDefinition]:
        return self.db.query(DatasetDefinition).filter(
            DatasetDefinition.id == dataset_id,
            DatasetDefinition.organization_id == self.org_id
        ).first()

    def list_all(self) -> List[DatasetDefinition]:
        return self.db.query(DatasetDefinition).filter(DatasetDefinition.organization_id == self.org_id).all()

class OntologyRepository(TenantScopedRepository):
    def create_object_type(self, payload: ObjectTypeCreate) -> ObjectType:
        ot = ObjectType(organization_id=self.org_id, **payload.model_dump())
        self.db.add(ot)
        self.db.commit()
        self.db.refresh(ot)
        return ot

    def get_object_type(self, type_id: int) -> Optional[ObjectType]:
        return self.db.query(ObjectType).filter(
            ObjectType.id == type_id,
            ObjectType.organization_id == self.org_id
        ).first()

    def upsert_instance(self, object_type_id: int, external_key: str, properties: Dict[str, Any], dataset_id: int = None) -> ObjectInstance:
        existing = self.db.query(ObjectInstance).filter(
            ObjectInstance.organization_id == self.org_id,
            ObjectInstance.object_type_id == object_type_id,
            ObjectInstance.external_key == external_key
        ).first()
        if existing:
            existing.properties = properties
            existing.updated_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(existing)
            return existing
        inst = ObjectInstance(
            organization_id=self.org_id,
            object_type_id=object_type_id,
            external_key=external_key,
            properties=properties,
            source_dataset_id=dataset_id
        )
        self.db.add(inst)
        self.db.commit()
        self.db.refresh(inst)
        return inst

    def list_instances(self, object_type_id: int) -> List[ObjectInstance]:
        return self.db.query(ObjectInstance).filter(
            ObjectInstance.organization_id == self.org_id,
            ObjectInstance.object_type_id == object_type_id
        ).all()

    def get_instance_by_key(self, object_type_id: int, external_key: str) -> Optional[ObjectInstance]:
        return self.db.query(ObjectInstance).filter(
            ObjectInstance.organization_id == self.org_id,
            ObjectInstance.object_type_id == object_type_id,
            ObjectInstance.external_key == external_key
        ).first()


# ==============================================================================
# MODULE 3, 4, 5: GENERIC CONNECTORS, INGESTION & TRANSFORMATION PIPELINE
# ==============================================================================
class ConnectorExtractor:
    """Module 3: Extracts raw records from CSV, JSON, or Simulated REST API."""
    @staticmethod
    def extract(connector: DataConnector) -> List[Dict[str, Any]]:
        ctype = connector.connector_type
        cfg = connector.config_json
        if ctype == "CSV":
            path = cfg.get("filepath")
            if not path or not os.path.exists(path):
                raise FileNotFoundError(f"CSV file not found: {path}")
            return pd.read_csv(path).replace({np.nan: None}).to_dict(orient="records")
        elif ctype == "JSON":
            path = cfg.get("filepath")
            if not path or not os.path.exists(path):
                raise FileNotFoundError(f"JSON file not found: {path}")
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        elif ctype == "REST_API":
            # SIMULATED API CONNECTOR: Returns realistic transaction payload
            return cfg.get("simulated_response", [
                {"tx_id": "TX-5001", "sku": "SKU-9001", "quantity": 2, "total_amount": 499.98, "currency": "USD"},
                {"tx_id": "TX-5002", "sku": "SKU-9002", "quantity": 1, "total_amount": 899.00, "currency": "USD"},
                {"tx_id": "TX-5001", "sku": "SKU-9001", "quantity": 2, "total_amount": 499.98, "currency": "USD"},
                {"tx_id": "TX-5003", "sku": "SKU-9003", "quantity": 3, "total_amount": None, "currency": "USD"}
            ])
        raise ValueError(f"Unsupported connector type: {ctype}")


class DataPipelineService:
    """Modules 4, 5, 7: Raw Ingestion -> Pandas Cleaning -> Ontology Materialization."""
    def __init__(self, db: Session, org_id: int, user_id: int):
        self.db = db
        self.org_id = org_id
        self.user_id = user_id
        self.ds_repo = DatasetRepository(db, org_id)
        self.ont_repo = OntologyRepository(db, org_id)
        self.audit = AuditRepository(db)

    def run_ingestion_and_transform(self, dataset_id: int, target_object_type_id: Optional[int] = None) -> Dict[str, Any]:
        dataset = self.ds_repo.get_by_id(dataset_id)
        if not dataset or not dataset.connector_id:
            raise HTTPException(status_code=404, detail="Dataset or linked connector not found in tenant.")

        connector = self.db.query(DataConnector).filter(
            DataConnector.id == dataset.connector_id,
            DataConnector.organization_id == self.org_id
        ).first()
        if not connector:
            raise HTTPException(status_code=404, detail="Connector not found.")

        run = PipelineRun(organization_id=self.org_id, dataset_id=dataset.id, status="RUNNING")
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)

        try:
            # 1. Extract & Store Raw Records
            raw_list = ConnectorExtractor.extract(connector)
            batch_id = str(uuid.uuid4())[:8]
            for rec in raw_list:
                self.db.add(RawRecord(
                    organization_id=self.org_id,
                    dataset_id=dataset.id,
                    ingestion_batch_id=batch_id,
                    raw_payload=rec
                ))
            self.db.commit()

            # 2. Clean & Transform with Pandas based on configurable schema_metadata
            df = pd.DataFrame(raw_list)
            initial_count = len(df)
            meta = dataset.schema_metadata or {}
            pk_col = meta.get("primary_key", df.columns[0])

            # Trim whitespace on string columns
            for col in df.select_dtypes(include=["object"]).columns:
                df[col] = df[col].apply(lambda x: x.strip() if isinstance(x, str) else x)

            # Deduplicate
            df = df.drop_duplicates(subset=[pk_col], keep="first").copy()
            dupes_removed = initial_count - len(df)

            # Impute nulls using configured rules
            nulls_imputed = 0
            impute_rules = meta.get("impute_rules", {})
            for col, strategy in impute_rules.items():
                if col in df.columns:
                    missing_cnt = int(df[col].isna().sum())
                    if missing_cnt > 0:
                        if strategy == "median":
                            df[col] = pd.to_numeric(df[col], errors="coerce")
                            df[col] = df[col].fillna(df[col].median())
                        else:
                            df[col] = df[col].fillna(strategy)
                        nulls_imputed += missing_cnt

            # 3. Materialize into Ontology ObjectInstances if target_object_type_id is provided
            materialized_count = 0
            if target_object_type_id:
                ot = self.ont_repo.get_object_type(target_object_type_id)
                if not ot:
                    raise HTTPException(status_code=404, detail="Target ObjectType not found in tenant.")
                clean_records = df.replace({np.nan: None}).to_dict(orient="records")
                for row in clean_records:
                    ext_key = str(row[ot.primary_key_field])
                    self.ont_repo.upsert_instance(ot.id, ext_key, row, dataset_id=dataset.id)
                    materialized_count += 1

            run.status = "SUCCESS"
            run.records_read = initial_count
            run.duplicates_removed = dupes_removed
            run.nulls_imputed = nulls_imputed
            run.records_loaded = len(df)
            run.completed_at = datetime.now(timezone.utc)
            self.db.commit()

            self.audit.log(self.org_id, self.user_id, "PIPELINE_RUN", "DATASET", dataset.id, {
                "batch_id": batch_id, "loaded": len(df), "materialized": materialized_count
            })

            return {
                "pipeline_run_id": run.id,
                "batch_id": batch_id,
                "status": run.status,
                "records_read": initial_count,
                "duplicates_removed": dupes_removed,
                "nulls_imputed": nulls_imputed,
                "clean_records": len(df),
                "ontology_objects_materialized": materialized_count
            }
        except Exception as exc:
            run.status = "FAILED"
            run.error_message = str(exc)
            run.completed_at = datetime.now(timezone.utc)
            self.db.commit()
            raise


# ==============================================================================
# MODULE 8: GENERIC ANALYTICS SERVICE
# ==============================================================================
class AnalyticsService(TenantScopedRepository):
    def get_tenant_summary(self) -> Dict[str, Any]:
        datasets = self.db.query(DatasetDefinition).filter(DatasetDefinition.organization_id == self.org_id).all()
        obj_types = self.db.query(ObjectType).filter(ObjectType.organization_id == self.org_id).all()
        instances = self.db.query(ObjectInstance).filter(ObjectInstance.organization_id == self.org_id).all()
        links = self.db.query(ObjectLink).filter(ObjectLink.organization_id == self.org_id).all()

        type_counts = []
        for ot in obj_types:
            cnt = sum(1 for i in instances if i.object_type_id == ot.id)
            type_counts.append({"object_type": ot.api_name, "instance_count": cnt})

        return {
            "organization_id": self.org_id,
            "total_datasets": len(datasets),
            "total_object_types": len(obj_types),
            "total_object_instances": len(instances),
            "total_ontology_links": len(links),
            "ontology_breakdown": type_counts
        }


# ==============================================================================
# MODULE 10 (PART B): MIDDLEWARE & GLOBAL ERROR HANDLING
# ==============================================================================
class RequestLoggingAndTimingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.time()
        response = await call_next(request)
        ms = round((time.time() - start) * 1000, 2)
        response.headers["X-Process-Time-Ms"] = str(ms)
        response.headers["X-Architecture"] = "Generic-Modular-Monolith"
        logger.info(f"[HTTP] {request.method} {request.url.path} -> {response.status_code} ({ms} ms)")
        return response


# ==============================================================================
# MODULE 9: MODULAR FASTAPI ROUTERS
# ==============================================================================
api_router = APIRouter(prefix="/api/v1")

@api_router.get("/health", tags=["System"])
def health_check():
    return {"status": "online", "engine": "SQLite" if is_sqlite else "PostgreSQL", "architecture": "Generic Modular Monolith"}

# --- Auth & Organizations ---
@api_router.post("/organizations", response_model=OrgResponse, status_code=201, tags=["Tenants"])
def create_organization(payload: OrgCreate, db: Session = Depends(get_db)):
    if db.query(Organization).filter(Organization.slug == payload.slug).first():
        raise HTTPException(status_code=400, detail="Organization slug already exists.")
    org = Organization(**payload.model_dump())
    db.add(org)
    db.commit()
    db.refresh(org)
    return org

@api_router.post("/users", response_model=UserResponse, status_code=201, tags=["Auth"])
def register_user(payload: UserCreate, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=400, detail="Email already registered.")
    user = User(
        organization_id=payload.organization_id,
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

@api_router.post("/auth/login", response_model=TokenResponse, tags=["Auth"])
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials.")
    AuditRepository(db).log(user.organization_id, user.id, "USER_LOGIN", "USER", user.id)
    return TokenResponse(access_token=create_access_token(user), organization_id=user.organization_id, role=user.role)

# --- Connectors & Datasets ---
@api_router.post("/connectors", response_model=ConnectorResponse, status_code=201, tags=["Connectors"])
def create_connector(payload: ConnectorCreate, user: User = Depends(require_roles(["ADMIN", "EDITOR"])), db: Session = Depends(get_db)):
    conn = DataConnector(organization_id=user.organization_id, **payload.model_dump())
    db.add(conn)
    db.commit()
    db.refresh(conn)
    AuditRepository(db).log(user.organization_id, user.id, "CREATE_CONNECTOR", "CONNECTOR", conn.id)
    return conn

@api_router.post("/datasets", response_model=DatasetResponse, status_code=201, tags=["Datasets"])
def create_dataset(payload: DatasetCreate, user: User = Depends(require_roles(["ADMIN", "EDITOR"])), db: Session = Depends(get_db)):
    ds = DatasetRepository(db, user.organization_id).create(payload)
    AuditRepository(db).log(user.organization_id, user.id, "CREATE_DATASET", "DATASET", ds.id)
    return ds

@api_router.get("/datasets/{dataset_id}", response_model=DatasetResponse, tags=["Datasets"])
def get_dataset(dataset_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ds = DatasetRepository(db, user.organization_id).get_by_id(dataset_id)
    if not ds:
        AuditRepository(db).log(user.organization_id, user.id, "TENANT_ISOLATION_BLOCK", "DATASET", dataset_id)
        raise HTTPException(status_code=404, detail="Dataset not found in your organization.")
    return ds

@api_router.post("/pipelines/run/{dataset_id}", tags=["Pipelines"])
def run_pipeline(dataset_id: int, target_object_type_id: Optional[int] = None, user: User = Depends(require_roles(["ADMIN", "EDITOR"])), db: Session = Depends(get_db)):
    svc = DataPipelineService(db, user.organization_id, user.id)
    return svc.run_ingestion_and_transform(dataset_id, target_object_type_id)

# --- Ontology Layer ---
@api_router.post("/ontology/object-types", response_model=ObjectTypeResponse, status_code=201, tags=["Ontology"])
def create_object_type(payload: ObjectTypeCreate, user: User = Depends(require_roles(["ADMIN", "EDITOR"])), db: Session = Depends(get_db)):
    ot = OntologyRepository(db, user.organization_id).create_object_type(payload)
    AuditRepository(db).log(user.organization_id, user.id, "CREATE_OBJECT_TYPE", "OBJECT_TYPE", ot.id, {"api_name": ot.api_name})
    return ot

@api_router.get("/ontology/object-types/{type_id}/objects", response_model=List[ObjectInstanceResponse], tags=["Ontology"])
def list_ontology_objects(type_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    repo = OntologyRepository(db, user.organization_id)
    if not repo.get_object_type(type_id):
        raise HTTPException(status_code=404, detail="ObjectType not found in your organization.")
    return repo.list_instances(type_id)

@api_router.post("/ontology/link-types", status_code=201, tags=["Ontology"])
def create_link_type(payload: LinkTypeCreate, user: User = Depends(require_roles(["ADMIN", "EDITOR"])), db: Session = Depends(get_db)):
    lt = LinkType(organization_id=user.organization_id, **payload.model_dump())
    db.add(lt)
    db.commit()
    db.refresh(lt)
    return {"id": lt.id, "api_name": lt.api_name}

@api_router.post("/ontology/links", status_code=201, tags=["Ontology"])
def create_object_link(payload: LinkCreateRequest, user: User = Depends(require_roles(["ADMIN", "EDITOR"])), db: Session = Depends(get_db)):
    link = ObjectLink(organization_id=user.organization_id, **payload.model_dump())
    db.add(link)
    db.commit()
    db.refresh(link)
    return {"id": link.id, "status": "linked"}

# --- Analytics & Audit ---
@api_router.get("/analytics/summary", tags=["Analytics"])
def get_analytics(user: User = Depends(require_roles(["ADMIN", "EDITOR", "ANALYST", "VIEWER"])), db: Session = Depends(get_db)):
    return AnalyticsService(db, user.organization_id).get_tenant_summary()

@api_router.get("/audit-logs", tags=["Audit"])
def get_audit_logs(user: User = Depends(require_roles(["ADMIN"])), db: Session = Depends(get_db)):
    logs = db.query(AuditLog).filter(AuditLog.organization_id == user.organization_id).order_by(AuditLog.id.desc()).limit(50).all()
    return [{"id": l.id, "action": l.action, "resource": l.resource_type, "resource_id": l.resource_id, "details": l.details} for l in logs]


def create_app() -> FastAPI:
    application = FastAPI(
        title="Generic Enterprise Data Platform (Palantir Foundry-Inspired)",
        description="Industry-Independent Multi-Tenant Modular Monolith with Dynamic Ontology",
        version="2.0.0"
    )
    application.add_middleware(RequestLoggingAndTimingMiddleware)
    application.include_router(api_router)
    return application


app = create_app()


# ==============================================================================
# END-TO-END MULTI-TENANT & ONTOLOGY DEMONSTRATION
# ==============================================================================
def run_demonstration():
    if os.path.exists("enterprise_platform.db"):
        os.remove("enterprise_platform.db")
    init_database()
    client = TestClient(app)

    print("\n--- 1. MULTI-TENANT & RBAC SETUP ---")
    org_a = client.post("/api/v1/organizations", json={"slug": "acme-corp", "name": "Acme Enterprise"}).json()
    org_b = client.post("/api/v1/organizations", json={"slug": "nova-retail", "name": "Nova Retail Group"}).json()

    demo_pw_a = secrets.token_urlsafe(12)
    demo_pw_b = secrets.token_urlsafe(12)
    demo_pw_c = secrets.token_urlsafe(12)

    client.post("/api/v1/users", json={"organization_id": org_a["id"], "username": "alice_admin", "email": "alice@acme.com", "password": demo_pw_a, "role": "ADMIN"})
    client.post("/api/v1/users", json={"organization_id": org_a["id"], "username": "bob_viewer", "email": "bob@acme.com", "password": demo_pw_b, "role": "VIEWER"})
    client.post("/api/v1/users", json={"organization_id": org_b["id"], "username": "carol_admin", "email": "carol@nova.com", "password": demo_pw_c, "role": "ADMIN"})

    tok_a_admin = client.post("/api/v1/auth/login", json={"email": "alice@acme.com", "password": demo_pw_a}).json()["access_token"]
    tok_a_viewer = client.post("/api/v1/auth/login", json={"email": "bob@acme.com", "password": demo_pw_b}).json()["access_token"]
    tok_b_admin = client.post("/api/v1/auth/login", json={"email": "carol@nova.com", "password": demo_pw_c}).json()["access_token"]

    hdr_a = {"Authorization": f"Bearer {tok_a_admin}"}
    hdr_a_view = {"Authorization": f"Bearer {tok_a_viewer}"}
    hdr_b = {"Authorization": f"Bearer {tok_b_admin}"}

    print("\n--- 2. ORG A (ACME): CONFIGURABLE DATASETS & ONTOLOGY ---")
    ot_dept = client.post("/api/v1/ontology/object-types", headers=hdr_a, json={
        "api_name": "Department", "display_name": "Corporate Department", "primary_key_field": "dept_id",
        "properties_schema": {"dept_name": "string", "budget_usd": "float", "location": "string"}
    }).json()
    ot_emp = client.post("/api/v1/ontology/object-types", headers=hdr_a, json={
        "api_name": "Employee", "display_name": "Staff Member", "primary_key_field": "emp_id",
        "properties_schema": {"full_name": "string", "dept_id": "string", "salary_usd": "float"}
    }).json()

    base_data = "enterprise_data_platform_prototype/data"
    conn_dept = client.post("/api/v1/connectors", headers=hdr_a, json={"name": "Dept CSV", "connector_type": "CSV", "config_json": {"filepath": f"{base_data}/acme_departments.csv"}}).json()
    conn_emp = client.post("/api/v1/connectors", headers=hdr_a, json={"name": "Emp JSON", "connector_type": "JSON", "config_json": {"filepath": f"{base_data}/acme_employees.json"}}).json()

    ds_dept = client.post("/api/v1/datasets", headers=hdr_a, json={"connector_id": conn_dept["id"], "name": "acme_departments", "schema_metadata": {"primary_key": "dept_id", "impute_rules": {"budget_usd": "median"}}}).json()
    ds_emp = client.post("/api/v1/datasets", headers=hdr_a, json={"connector_id": conn_emp["id"], "name": "acme_employees", "schema_metadata": {"primary_key": "emp_id", "impute_rules": {"salary_usd": "median"}}}).json()

    print("Dept Pipeline:", client.post(f"/api/v1/pipelines/run/{ds_dept['id']}?target_object_type_id={ot_dept['id']}", headers=hdr_a).json())
    print("Emp Pipeline:", client.post(f"/api/v1/pipelines/run/{ds_emp['id']}?target_object_type_id={ot_emp['id']}", headers=hdr_a).json())

    print("\n--- 3. ORG B (NOVA): DIFFERENT INDUSTRY & SIMULATED REST API CONNECTOR ---")
    ot_prod = client.post("/api/v1/ontology/object-types", headers=hdr_b, json={
        "api_name": "Product", "display_name": "Retail SKU", "primary_key_field": "sku",
        "properties_schema": {"product_name": "string", "category": "string", "unit_price": "float"}
    }).json()
    conn_prod = client.post("/api/v1/connectors", headers=hdr_b, json={"name": "Product CSV", "connector_type": "CSV", "config_json": {"filepath": f"{base_data}/nova_products.csv"}}).json()
    ds_prod = client.post("/api/v1/datasets", headers=hdr_b, json={"connector_id": conn_prod["id"], "name": "nova_products", "schema_metadata": {"primary_key": "sku", "impute_rules": {"category": "General", "stock_qty": "median"}}}).json()
    print("Nova Product Pipeline:", client.post(f"/api/v1/pipelines/run/{ds_prod['id']}?target_object_type_id={ot_prod['id']}", headers=hdr_b).json())

    ot_tx = client.post("/api/v1/ontology/object-types", headers=hdr_b, json={
        "api_name": "Transaction", "display_name": "POS Transaction", "primary_key_field": "tx_id",
        "properties_schema": {"sku": "string", "quantity": "int", "total_amount": "float"}
    }).json()
    conn_api = client.post("/api/v1/connectors", headers=hdr_b, json={"name": "POS API", "connector_type": "REST_API", "config_json": {}}).json()
    ds_tx = client.post("/api/v1/datasets", headers=hdr_b, json={"connector_id": conn_api["id"], "name": "nova_transactions", "schema_metadata": {"primary_key": "tx_id", "impute_rules": {"total_amount": "median"}}}).json()
    print("Nova API Pipeline:", client.post(f"/api/v1/pipelines/run/{ds_tx['id']}?target_object_type_id={ot_tx['id']}", headers=hdr_b).json())

    print("\n--- 4. MULTI-TENANT & RBAC SECURITY VERIFICATION ---")
    cross_tenant_res = client.get(f"/api/v1/datasets/{ds_prod['id']}", headers=hdr_a)
    print(f"Cross-Tenant Access (Org A -> Org B Dataset): HTTP {cross_tenant_res.status_code} | {cross_tenant_res.json()}")

    rbac_res = client.post("/api/v1/ontology/object-types", headers=hdr_a_view, json={"api_name": "HackType", "display_name": "Hack", "primary_key_field": "id"})
    print(f"RBAC Enforcement (VIEWER -> Create ObjectType): HTTP {rbac_res.status_code} | {rbac_res.json()}")

    print("\n--- 5. ANALYTICS & AUDIT LOGS ---")
    print("Org A Analytics:", client.get("/api/v1/analytics/summary", headers=hdr_a).json())
    print("Org B Analytics:", client.get("/api/v1/analytics/summary", headers=hdr_b).json())
    print("Org A Audit Trail Count:", len(client.get("/api/v1/audit-logs", headers=hdr_a).json()))


if __name__ == "__main__":
    run_demonstration()
