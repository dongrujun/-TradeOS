from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import text

from app.core.database import SessionLocal
from app.services.trade_bol_service import run_importyeti_bol_for_customer


router = APIRouter(
    prefix="/api/trade-bol",
    tags=["trade-bol"],
)


def _json_loads(value: Any, default: Any = None) -> Any:
    if default is None:
        default = []
    if value is None or value == "":
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except Exception:
        return default


def _row_to_dict(row):
    return dict(row) if row else None


@router.get("/customers/{customer_id}/summary")
def get_customer_trade_bol_summary(customer_id: int):
    db = SessionLocal()
    try:
        customer = db.execute(text("""
            SELECT TOP 1
              id,
              company_name,
              customs_query_name,
              company_name_guard_status,
              company_name_confidence,
              domain,
              website
            FROM trade_customers
            WHERE id=:customer_id
            
        """), {"customer_id": customer_id}).mappings().first()

        summary = db.execute(text("""
            SELECT TOP 1
              id,
              customer_id,
              provider,
              query_name,
              company_name,
              domain,
              website,
              query_status,
              shipment_count,
              buyer_count,
              supplier_count,
              first_shipment_date,
              last_shipment_date,
              buyers_json,
              suppliers_json,
              product_descriptions_json,
              ports_json,
              countries_json,
              latest_run_id,
              error_message,
              created_at,
              updated_at
            FROM customer_trade_summary
            WHERE customer_id=:customer_id
              AND provider='apify_importyeti'
            
        """), {"customer_id": customer_id}).mappings().first()

        shipments = db.execute(text("""
            SELECT TOP 30
              id,
              customer_id,
              record_type,
              query_name,
              target_name,
              target_url,
              bol_number,
              master_bill_of_lading,
              carrier_code,
              shipment_date,
              arrival_date,
              shipper_name,
              consignee_name,
              counterparty_name,
              counterparty_url,
              counterparty_country,
              notify_party,
              product_description,
              hs_code,
              quantity,
              quantity_unit,
              weight,
              weight_kg,
              container_count,
              vessel,
              origin_port,
              destination_port,
              origin_country,
              destination_country,
              source_url,
              created_at,
              updated_at
            FROM customer_trade_shipments
            WHERE customer_id=:customer_id
              AND provider='apify_importyeti'
            ORDER BY shipment_date DESC, id DESC
            
        """), {"customer_id": customer_id}).mappings().all()

        latest_runs = db.execute(text("""
            SELECT TOP 5
              id,
              customer_id,
              provider,
              actor_id,
              query_name,
              status,
              result_count,
              LEFT(error_message, 800) AS error_message,
              started_at,
              finished_at,
              created_at,
              updated_at
            FROM customer_trade_runs
            WHERE customer_id=:customer_id
            ORDER BY id DESC
            
        """), {"customer_id": customer_id}).mappings().all()

        summary_dict = _row_to_dict(summary)

        if summary_dict:
            summary_dict["buyers"] = _json_loads(summary_dict.pop("buyers_json", None), [])
            summary_dict["suppliers"] = _json_loads(summary_dict.pop("suppliers_json", None), [])
            summary_dict["product_descriptions"] = _json_loads(summary_dict.pop("product_descriptions_json", None), [])
            summary_dict["ports"] = _json_loads(summary_dict.pop("ports_json", None), [])
            summary_dict["countries"] = _json_loads(summary_dict.pop("countries_json", None), [])

        return {
            "success": True,
            "data": {
                "customer": _row_to_dict(customer),
                "summary": summary_dict,
                "shipments": [dict(r) for r in shipments],
                "latest_runs": [dict(r) for r in latest_runs],
            }
        }

    finally:
        db.close()


@router.post("/customers/{customer_id}/run")
def run_customer_trade_bol(
    customer_id: int,
    max_items: int = Query(default=5, ge=1, le=50),
    dry_run: bool = Query(default=False),
):
    db = SessionLocal()
    try:
        result = run_importyeti_bol_for_customer(
            db,
            customer_id=customer_id,
            max_items=max_items,
            dry_run=dry_run,
        )
        return {
            "success": bool(result.get("success")),
            "data": result,
        }
    finally:
        db.close()


@router.get("/ready-trade_customers")
def list_trade_bol_ready_customers(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    db = SessionLocal()
    try:
        rows = db.execute(text("""
            SELECT
              c.id,
              c.company_name,
              c.customs_query_name,
              c.company_name_guard_status,
              c.company_name_confidence,
              c.domain,
              c.website,
              s.query_status,
              s.shipment_count,
              s.last_shipment_date,
              s.updated_at AS trade_updated_at
            FROM trade_customers c
            LEFT JOIN customer_trade_summary s
              ON s.customer_id = c.id
             AND s.provider='apify_importyeti'
            WHERE c.company_name_guard_status='customs_ready'
              AND c.customs_query_name IS NOT NULL
              AND c.customs_query_name <> ''
            ORDER BY
              CASE WHEN s.id IS NULL THEN 0 ELSE 1 END ASC,
              c.id DESC
            OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
        """), {
            "limit": limit,
            "offset": offset,
        }).mappings().all()

        return {
            "success": True,
            "data": {
                "items": [dict(r) for r in rows],
                "limit": limit,
                "offset": offset,
            }
        }
    finally:
        db.close()
