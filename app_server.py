"""
Full-Stack Server Wrapper for the Generic Enterprise Data Platform.
Extends standalone_prototype.py with:
- Read endpoints for Connectors, Datasets, PipelineRuns, ObjectTypes, LinkTypes, ObjectLinks, and Analytics Overview
- Automatic demo data seeding (Acme Enterprise & Nova Retail Group) on first startup
- CORS middleware & static frontend serving at http://127.0.0.1:8000/
"""

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SECRET_FILE = BASE_DIR / ".platform_secret"
if "PLATFORM_SECRET_KEY" not in os.environ:
    if SECRET_FILE.exists():
        os.environ["PLATFORM_SECRET_KEY"] = SECRET_FILE.read_text(encoding="utf-8").strip()
    else:
        key = secrets.token_hex(32)
        SECRET_FILE.write_text(key, encoding="utf-8")
        os.environ["PLATFORM_SECRET_KEY"] = key

os.environ.setdefault("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'enterprise_platform.db').as_posix()}")

from fastapi import APIRouter, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session

import standalone_prototype as core

DEMO_CREDENTIALS = {
    "alice@acme.com": "acme-admin-demo",
    "bob@acme.com": "acme-viewer-demo",
    "carol@nova.com": "nova-admin-demo",
}


def seed_demo_data(db: Session, reset: bool = False) -> dict:
    """Populate Acme Enterprise (HR) and Nova Retail Group (Retail) if DB is empty or reset requested."""
    if reset:
        core.Base.metadata.drop_all(bind=core.engine)
        core.Base.metadata.create_all(bind=core.engine)
    elif db.query(core.Organization).count() > 0:
        return {"seeded": False, "message": "Database already populated"}

    data_dir = BASE_DIR / "data"

    # 1. Organizations
    org_a = core.Organization(slug="acme-corp", name="Acme Enterprise", plan_tier="ENTERPRISE")
    org_b = core.Organization(slug="nova-retail", name="Nova Retail Group", plan_tier="ENTERPRISE")
    db.add_all([org_a, org_b])
    db.commit()
    db.refresh(org_a)
    db.refresh(org_b)

    # 2. Users
    alice = core.User(
        organization_id=org_a.id, username="alice_admin", email="alice@acme.com",
        password_hash=core.hash_password(DEMO_CREDENTIALS["alice@acme.com"]), role="ADMIN"
    )
    bob = core.User(
        organization_id=org_a.id, username="bob_viewer", email="bob@acme.com",
        password_hash=core.hash_password(DEMO_CREDENTIALS["bob@acme.com"]), role="VIEWER"
    )
    carol = core.User(
        organization_id=org_b.id, username="carol_admin", email="carol@nova.com",
        password_hash=core.hash_password(DEMO_CREDENTIALS["carol@nova.com"]), role="ADMIN"
    )
    db.add_all([alice, bob, carol])
    db.commit()
    db.refresh(alice)
    db.refresh(bob)
    db.refresh(carol)

    # 3. Org A: Department & Employee Ontology + Pipelines
    ot_dept = core.ObjectType(
        organization_id=org_a.id, api_name="Department", display_name="Corporate Department",
        primary_key_field="dept_id",
        properties_schema={"dept_name": "string", "budget_usd": "float", "location": "string"}
    )
    ot_emp = core.ObjectType(
        organization_id=org_a.id, api_name="Employee", display_name="Staff Member",
        primary_key_field="emp_id",
        properties_schema={"full_name": "string", "dept_id": "string", "job_title": "string", "salary_usd": "float", "status": "string"}
    )
    db.add_all([ot_dept, ot_emp])
    db.commit()
    db.refresh(ot_dept)
    db.refresh(ot_emp)

    lt_works = core.LinkType(
        organization_id=org_a.id, api_name="WORKS_IN",
        source_type_id=ot_emp.id, target_type_id=ot_dept.id, cardinality="MANY_TO_ONE"
    )
    db.add(lt_works)
    db.commit()
    db.refresh(lt_works)

    conn_dept = core.DataConnector(
        organization_id=org_a.id, name="Dept CSV", connector_type="CSV",
        config_json={"filepath": str(data_dir / "acme_departments.csv")}
    )
    conn_emp = core.DataConnector(
        organization_id=org_a.id, name="Emp JSON", connector_type="JSON",
        config_json={"filepath": str(data_dir / "acme_employees.json")}
    )
    db.add_all([conn_dept, conn_emp])
    db.commit()
    db.refresh(conn_dept)
    db.refresh(conn_emp)

    ds_dept = core.DatasetDefinition(
        organization_id=org_a.id, connector_id=conn_dept.id, name="acme_departments",
        description="Department budgets & locations (CSV)",
        schema_metadata={"primary_key": "dept_id", "impute_rules": {"budget_usd": "median"}}
    )
    ds_emp = core.DatasetDefinition(
        organization_id=org_a.id, connector_id=conn_emp.id, name="acme_employees",
        description="Employee directory & compensation (JSON)",
        schema_metadata={"primary_key": "emp_id", "impute_rules": {"salary_usd": "median"}}
    )
    db.add_all([ds_dept, ds_emp])
    db.commit()
    db.refresh(ds_dept)
    db.refresh(ds_emp)

    svc_a = core.DataPipelineService(db, org_a.id, alice.id)
    svc_a.run_ingestion_and_transform(ds_dept.id, ot_dept.id)
    svc_a.run_ingestion_and_transform(ds_emp.id, ot_emp.id)

    dept_map = {
        inst.external_key: inst.id
        for inst in db.query(core.ObjectInstance).filter(
            core.ObjectInstance.organization_id == org_a.id,
            core.ObjectInstance.object_type_id == ot_dept.id
        ).all()
    }
    emp_objs = db.query(core.ObjectInstance).filter(
        core.ObjectInstance.organization_id == org_a.id,
        core.ObjectInstance.object_type_id == ot_emp.id
    ).all()
    for emp in emp_objs:
        d_key = emp.properties.get("dept_id")
        if d_key in dept_map:
            db.add(core.ObjectLink(
                organization_id=org_a.id, link_type_id=lt_works.id,
                source_instance_id=emp.id, target_instance_id=dept_map[d_key]
            ))
    db.commit()

    # 4. Org B: Product & Transaction Ontology + Pipelines
    ot_prod = core.ObjectType(
        organization_id=org_b.id, api_name="Product", display_name="Retail SKU",
        primary_key_field="sku",
        properties_schema={"product_name": "string", "category": "string", "unit_price": "float", "stock_qty": "float"}
    )
    ot_tx = core.ObjectType(
        organization_id=org_b.id, api_name="Transaction", display_name="POS Transaction",
        primary_key_field="tx_id",
        properties_schema={"sku": "string", "quantity": "int", "total_amount": "float"}
    )
    db.add_all([ot_prod, ot_tx])
    db.commit()
    db.refresh(ot_prod)
    db.refresh(ot_tx)

    lt_ordered = core.LinkType(
        organization_id=org_b.id, api_name="PURCHASED_PRODUCT",
        source_type_id=ot_tx.id, target_type_id=ot_prod.id, cardinality="MANY_TO_ONE"
    )
    db.add(lt_ordered)
    db.commit()
    db.refresh(lt_ordered)

    conn_prod = core.DataConnector(
        organization_id=org_b.id, name="Product CSV", connector_type="CSV",
        config_json={"filepath": str(data_dir / "nova_products.csv")}
    )
    conn_api = core.DataConnector(
        organization_id=org_b.id, name="POS REST API", connector_type="REST_API",
        config_json={}
    )
    db.add_all([conn_prod, conn_api])
    db.commit()
    db.refresh(conn_prod)
    db.refresh(conn_api)

    ds_prod = core.DatasetDefinition(
        organization_id=org_b.id, connector_id=conn_prod.id, name="nova_products",
        description="Retail SKU catalog (CSV)",
        schema_metadata={"primary_key": "sku", "impute_rules": {"category": "General", "stock_qty": "median"}}
    )
    ds_tx = core.DatasetDefinition(
        organization_id=org_b.id, connector_id=conn_api.id, name="nova_transactions",
        description="Point-of-sale transactions (Simulated REST API)",
        schema_metadata={"primary_key": "tx_id", "impute_rules": {"total_amount": "median"}}
    )
    db.add_all([ds_prod, ds_tx])
    db.commit()
    db.refresh(ds_prod)
    db.refresh(ds_tx)

    svc_b = core.DataPipelineService(db, org_b.id, carol.id)
    svc_b.run_ingestion_and_transform(ds_prod.id, ot_prod.id)
    svc_b.run_ingestion_and_transform(ds_tx.id, ot_tx.id)

    prod_map = {
        inst.external_key: inst.id
        for inst in db.query(core.ObjectInstance).filter(
            core.ObjectInstance.organization_id == org_b.id,
            core.ObjectInstance.object_type_id == ot_prod.id
        ).all()
    }
    tx_objs = db.query(core.ObjectInstance).filter(
        core.ObjectInstance.organization_id == org_b.id,
        core.ObjectInstance.object_type_id == ot_tx.id
    ).all()
    for tx in tx_objs:
        sku = tx.properties.get("sku")
        if sku in prod_map:
            db.add(core.ObjectLink(
                organization_id=org_b.id, link_type_id=lt_ordered.id,
                source_instance_id=tx.id, target_instance_id=prod_map[sku]
            ))
    db.commit()

    return {"seeded": True, "message": "Seeded Acme Enterprise & Nova Retail Group"}


extra_router = APIRouter(prefix="/api/v1")


@extra_router.get("/organizations/me", tags=["Tenants"])
def get_my_org(user: core.User = Depends(core.get_current_user), db: Session = Depends(core.get_db)):
    org = db.query(core.Organization).filter(core.Organization.id == user.organization_id).first()
    return {
        "organization_id": org.id,
        "slug": org.slug,
        "name": org.name,
        "plan_tier": org.plan_tier,
        "user_id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
    }


@extra_router.get("/connectors", tags=["Connectors"])
def list_connectors(user: core.User = Depends(core.get_current_user), db: Session = Depends(core.get_db)):
    rows = db.query(core.DataConnector).filter(core.DataConnector.organization_id == user.organization_id).all()
    return [
        {"id": c.id, "name": c.name, "connector_type": c.connector_type, "config_json": c.config_json}
        for c in rows
    ]


@extra_router.get("/datasets", tags=["Datasets"])
def list_datasets(user: core.User = Depends(core.get_current_user), db: Session = Depends(core.get_db)):
    rows = db.query(core.DatasetDefinition).filter(core.DatasetDefinition.organization_id == user.organization_id).all()
    return [
        {
            "id": d.id,
            "connector_id": d.connector_id,
            "name": d.name,
            "description": d.description,
            "schema_metadata": d.schema_metadata,
            "version": d.version,
        }
        for d in rows
    ]


@extra_router.get("/pipelines/runs", tags=["Pipelines"])
def list_pipeline_runs(user: core.User = Depends(core.get_current_user), db: Session = Depends(core.get_db)):
    runs = (
        db.query(core.PipelineRun)
        .filter(core.PipelineRun.organization_id == user.organization_id)
        .order_by(core.PipelineRun.id.desc())
        .all()
    )
    ds_names = {
        d.id: d.name
        for d in db.query(core.DatasetDefinition).filter(core.DatasetDefinition.organization_id == user.organization_id).all()
    }
    return [
        {
            "id": r.id,
            "dataset_id": r.dataset_id,
            "dataset_name": ds_names.get(r.dataset_id, f"Dataset #{r.dataset_id}"),
            "status": r.status,
            "records_read": r.records_read,
            "duplicates_removed": r.duplicates_removed,
            "nulls_imputed": r.nulls_imputed,
            "records_loaded": r.records_loaded,
            "started_at": r.started_at.isoformat() if r.started_at else None,
        }
        for r in runs
    ]


@extra_router.get("/ontology/object-types", tags=["Ontology"])
def list_object_types(user: core.User = Depends(core.get_current_user), db: Session = Depends(core.get_db)):
    types = db.query(core.ObjectType).filter(core.ObjectType.organization_id == user.organization_id).all()
    instances = db.query(core.ObjectInstance).filter(core.ObjectInstance.organization_id == user.organization_id).all()
    return [
        {
            "id": ot.id,
            "api_name": ot.api_name,
            "display_name": ot.display_name,
            "primary_key_field": ot.primary_key_field,
            "properties_schema": ot.properties_schema,
            "instance_count": sum(1 for i in instances if i.object_type_id == ot.id),
        }
        for ot in types
    ]


@extra_router.get("/ontology/link-types", tags=["Ontology"])
def list_link_types(user: core.User = Depends(core.get_current_user), db: Session = Depends(core.get_db)):
    lts = db.query(core.LinkType).filter(core.LinkType.organization_id == user.organization_id).all()
    ots = {
        ot.id: ot.api_name
        for ot in db.query(core.ObjectType).filter(core.ObjectType.organization_id == user.organization_id).all()
    }
    return [
        {
            "id": lt.id,
            "api_name": lt.api_name,
            "source_type_id": lt.source_type_id,
            "source_type_name": ots.get(lt.source_type_id, "?"),
            "target_type_id": lt.target_type_id,
            "target_type_name": ots.get(lt.target_type_id, "?"),
            "cardinality": lt.cardinality,
        }
        for lt in lts
    ]


@extra_router.get("/ontology/links", tags=["Ontology"])
def list_object_links(user: core.User = Depends(core.get_current_user), db: Session = Depends(core.get_db)):
    links = db.query(core.ObjectLink).filter(core.ObjectLink.organization_id == user.organization_id).all()
    lts = {
        lt.id: lt.api_name
        for lt in db.query(core.LinkType).filter(core.LinkType.organization_id == user.organization_id).all()
    }
    ots = {
        ot.id: ot.api_name
        for ot in db.query(core.ObjectType).filter(core.ObjectType.organization_id == user.organization_id).all()
    }
    insts = {
        inst.id: inst
        for inst in db.query(core.ObjectInstance).filter(core.ObjectInstance.organization_id == user.organization_id).all()
    }
    result = []
    for lnk in links:
        src = insts.get(lnk.source_instance_id)
        tgt = insts.get(lnk.target_instance_id)
        result.append({
            "id": lnk.id,
            "link_type_id": lnk.link_type_id,
            "link_type_name": lts.get(lnk.link_type_id, "LINK"),
            "source_instance_id": lnk.source_instance_id,
            "source_external_key": src.external_key if src else "?",
            "source_type_name": ots.get(src.object_type_id, "?") if src else "?",
            "target_instance_id": lnk.target_instance_id,
            "target_external_key": tgt.external_key if tgt else "?",
            "target_type_name": ots.get(tgt.object_type_id, "?") if tgt else "?",
        })
    return result


@extra_router.get("/ontology/graph", tags=["Ontology"])
def get_ontology_graph(user: core.User = Depends(core.get_current_user), db: Session = Depends(core.get_db)):
    ots = db.query(core.ObjectType).filter(core.ObjectType.organization_id == user.organization_id).all()
    lts = db.query(core.LinkType).filter(core.LinkType.organization_id == user.organization_id).all()
    insts = db.query(core.ObjectInstance).filter(core.ObjectInstance.organization_id == user.organization_id).all()
    links = db.query(core.ObjectLink).filter(core.ObjectLink.organization_id == user.organization_id).all()

    ot_map = {ot.id: ot.api_name for ot in ots}
    lt_map = {lt.id: lt.api_name for lt in lts}

    return {
        "object_types": [
            {"id": ot.id, "api_name": ot.api_name, "display_name": ot.display_name, "primary_key_field": ot.primary_key_field}
            for ot in ots
        ],
        "link_types": [
            {"id": lt.id, "api_name": lt.api_name, "source_type_id": lt.source_type_id, "target_type_id": lt.target_type_id, "cardinality": lt.cardinality}
            for lt in lts
        ],
        "nodes": [
            {
                "id": inst.id,
                "object_type_id": inst.object_type_id,
                "object_type_name": ot_map.get(inst.object_type_id, "Object"),
                "external_key": inst.external_key,
                "properties": inst.properties,
            }
            for inst in insts
        ],
        "edges": [
            {
                "id": lnk.id,
                "link_type_id": lnk.link_type_id,
                "label": lt_map.get(lnk.link_type_id, "LINK"),
                "source": lnk.source_instance_id,
                "target": lnk.target_instance_id,
            }
            for lnk in links
        ],
    }


@extra_router.get("/lineage", tags=["Lineage"])
def get_data_lineage(user: core.User = Depends(core.get_current_user), db: Session = Depends(core.get_db)):
    """Data Lineage: Connector -> Dataset -> PipelineRun -> ObjectType."""
    conns = db.query(core.DataConnector).filter(core.DataConnector.organization_id == user.organization_id).all()
    datasets = db.query(core.DatasetDefinition).filter(core.DatasetDefinition.organization_id == user.organization_id).all()
    runs = db.query(core.PipelineRun).filter(core.PipelineRun.organization_id == user.organization_id).all()
    ots = db.query(core.ObjectType).filter(core.ObjectType.organization_id == user.organization_id).all()
    insts = db.query(core.ObjectInstance).filter(core.ObjectInstance.organization_id == user.organization_id).all()
    raws = db.query(core.RawRecord).filter(core.RawRecord.organization_id == user.organization_id).all()

    latest_run = {}
    for r in runs:
        if r.dataset_id not in latest_run or r.id > latest_run[r.dataset_id].id:
            latest_run[r.dataset_id] = r

    raw_counts = {}
    for rr in raws:
        raw_counts[rr.dataset_id] = raw_counts.get(rr.dataset_id, 0) + 1

    ds_to_ot = set()
    for inst in insts:
        if inst.source_dataset_id:
            ds_to_ot.add((inst.source_dataset_id, inst.object_type_id))

    return {
        "connectors": [
            {"id": c.id, "name": c.name, "connector_type": c.connector_type}
            for c in conns
        ],
        "datasets": [
            {
                "id": d.id,
                "name": d.name,
                "connector_id": d.connector_id,
                "raw_records": raw_counts.get(d.id, 0),
                "latest_run": (
                    {
                        "id": latest_run[d.id].id,
                        "status": latest_run[d.id].status,
                        "records_read": latest_run[d.id].records_read,
                        "duplicates_removed": latest_run[d.id].duplicates_removed,
                        "nulls_imputed": latest_run[d.id].nulls_imputed,
                        "records_loaded": latest_run[d.id].records_loaded,
                    }
                    if d.id in latest_run
                    else None
                ),
            }
            for d in datasets
        ],
        "object_types": [
            {
                "id": ot.id,
                "api_name": ot.api_name,
                "instance_count": sum(1 for i in insts if i.object_type_id == ot.id),
            }
            for ot in ots
        ],
        "dataset_to_object_type": [
            {"dataset_id": ds_id, "object_type_id": ot_id} for ds_id, ot_id in sorted(ds_to_ot)
        ],
    }


@extra_router.get("/datasets/{dataset_id}/raw-records", tags=["Contour"])
def get_raw_records(dataset_id: int, user: core.User = Depends(core.get_current_user), db: Session = Depends(core.get_db)):
    """Contour: Inspect raw staged records for a dataset."""
    ds = db.query(core.DatasetDefinition).filter(
        core.DatasetDefinition.id == dataset_id,
        core.DatasetDefinition.organization_id == user.organization_id,
    ).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found in your organization.")
    rows = (
        db.query(core.RawRecord)
        .filter(core.RawRecord.organization_id == user.organization_id, core.RawRecord.dataset_id == dataset_id)
        .order_by(core.RawRecord.id.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": r.id,
            "batch_id": r.ingestion_batch_id,
            "raw_payload": r.raw_payload,
            "ingested_at": r.ingested_at.isoformat() if r.ingested_at else None,
        }
        for r in rows
    ]


class ObjectActionPayload(BaseModel):
    action_name: str
    updates: dict


@extra_router.post("/ontology/objects/{instance_id}/action", tags=["Workshop"])
def apply_workshop_action(
    instance_id: int,
    payload: ObjectActionPayload,
    user: core.User = Depends(core.require_roles(["ADMIN", "EDITOR"])),
    db: Session = Depends(core.get_db),
):
    """Workshop: Apply an operational write-back action to an Ontology ObjectInstance."""
    inst = db.query(core.ObjectInstance).filter(
        core.ObjectInstance.id == instance_id,
        core.ObjectInstance.organization_id == user.organization_id,
    ).first()
    if not inst:
        raise HTTPException(status_code=404, detail="ObjectInstance not found in your organization.")

    merged = dict(inst.properties or {})
    merged.update(payload.updates)
    inst.properties = merged
    db.commit()
    db.refresh(inst)

    core.AuditRepository(db).log(
        user.organization_id,
        user.id,
        "WORKSHOP_ACTION",
        "OBJECT_INSTANCE",
        inst.id,
        {"action_name": payload.action_name, "updates": payload.updates},
    )
    return {"id": inst.id, "external_key": inst.external_key, "properties": inst.properties}


@extra_router.get("/analytics/overview", tags=["Analytics"])
def get_analytics_overview(user: core.User = Depends(core.get_current_user), db: Session = Depends(core.get_db)):
    summary = core.AnalyticsService(db, user.organization_id).get_tenant_summary()
    runs = db.query(core.PipelineRun).filter(core.PipelineRun.organization_id == user.organization_id).all()
    summary["quality_totals"] = {
        "records_read": sum(r.records_read or 0 for r in runs),
        "duplicates_removed": sum(r.duplicates_removed or 0 for r in runs),
        "nulls_imputed": sum(r.nulls_imputed or 0 for r in runs),
        "records_loaded": sum(r.records_loaded or 0 for r in runs),
        "total_runs": len(runs),
    }
    return summary


@extra_router.post("/demo/reset", tags=["Demo"])
def reset_demo(db: Session = Depends(core.get_db)):
    res = seed_demo_data(db, reset=True)
    return {**res, "demo_credentials": DEMO_CREDENTIALS}


@extra_router.get("/demo/accounts", tags=["Demo"])
def get_demo_accounts():
    return {
        "accounts": [
            {"label": "Acme Enterprise (Alice · ADMIN)", "email": "alice@acme.com", "password": DEMO_CREDENTIALS["alice@acme.com"], "org": "Acme Enterprise", "role": "ADMIN"},
            {"label": "Acme Enterprise (Bob · VIEWER)", "email": "bob@acme.com", "password": DEMO_CREDENTIALS["bob@acme.com"], "org": "Acme Enterprise", "role": "VIEWER"},
            {"label": "Nova Retail Group (Carol · ADMIN)", "email": "carol@nova.com", "password": DEMO_CREDENTIALS["carol@nova.com"], "org": "Nova Retail Group", "role": "ADMIN"},
        ]
    }


app = core.app
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(extra_router)

FRONTEND_DIR = BASE_DIR / "frontend"
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.on_event("startup")
def on_startup():
    core.init_database()
    db = core.SessionLocal()
    try:
        alice = db.query(core.User).filter(core.User.email == "alice@acme.com").first()
        needs_reset = (
            db.query(core.Organization).count() == 0
            or not alice
            or not core.verify_password(DEMO_CREDENTIALS["alice@acme.com"], alice.password_hash)
        )
        if needs_reset:
            seed_demo_data(db, reset=True)
    finally:
        db.close()


@app.get("/", include_in_schema=False)
def serve_frontend():
    return FileResponse(
        str(FRONTEND_DIR / "index.html"),
        headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app_server:app", host="127.0.0.1", port=8000, reload=False)
