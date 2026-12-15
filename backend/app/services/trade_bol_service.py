from __future__ import annotations

import os
import json
import time
import hashlib
import urllib.parse
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session


APIFY_BASE_URL = "https://api.apify.com/v2"


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _json_dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value or default)
    except Exception:
        return default


def _normalize_name(value: str | None) -> str:
    value = (value or "").strip()
    value = " ".join(value.split())
    return value


def _stable_hash(data: Any) -> str:
    raw = _json_dumps(data)
    return hashlib.sha256(raw.encode("utf-8", errors="ignore")).hexdigest()


def _pick_first(item: dict[str, Any], keys: list[str], default: Any = None) -> Any:
    for key in keys:
        if key in item and item.get(key) not in (None, ""):
            return item.get(key)
    return default


def _build_importyeti_input(query_name: str, max_items: int) -> dict[str, Any]:
    """
    不同 ImportYeti Actor 的 input schema 可能不一样。
    这里先给出兼容式输入；如果 actor 返回字段不对，下一步根据 schema 微调。
    """
    return {
        "query": query_name,
        "companyName": query_name,
        "search": query_name,
        "keyword": query_name,
        "maxItems": max_items,
        "maxResults": max_items,
        "limit": max_items,
    }


def _clean_text(value: Any) -> str:
    value = "" if value is None else str(value)
    value = value.replace("\u200c", "").replace("\u200b", "").replace("\ufeff", "")
    value = " ".join(value.split())
    return value.strip()


def _normalize_shipment_item(item: dict[str, Any], customer_id: int, query_name: str) -> dict[str, Any]:
    record_type = _clean_text(item.get("record_type") or item.get("source") or "")

    target_name = _clean_text(_pick_first(item, ["target_name", "targetName"], ""))
    target_url = _clean_text(_pick_first(item, ["target_url", "targetUrl"], ""))
    counterparty_name = _clean_text(_pick_first(item, ["counterparty_name", "counterpartyName"], ""))
    counterparty_url = _clean_text(_pick_first(item, ["counterparty_url", "counterpartyUrl"], ""))
    counterparty_country = _clean_text(_pick_first(item, ["counterparty_country", "counterpartyCountry"], ""))

    bol_number = _clean_text(_pick_first(item, [
        "bill_of_lading", "bol_number", "bolNumber", "billOfLading",
        "bill_of_lading_number", "bol", "masterBillOfLading"
    ], ""))

    master_bill = _clean_text(_pick_first(item, [
        "master_bill_of_lading", "masterBillOfLading"
    ], ""))

    product = _clean_text(_pick_first(item, [
        "product_description", "productDescription", "description",
        "goodsDescription", "commodity", "itemDescription", "product"
    ], ""))

    shipment_date = _clean_text(_pick_first(item, [
        "shipment_date", "shipmentDate", "arrival_date", "arrivalDate",
        "date", "importDate"
    ], ""))

    shipper = _clean_text(_pick_first(item, [
        "shipper_name", "shipper", "supplier", "supplierName",
        "exporter", "exporterName"
    ], ""))

    consignee = _clean_text(_pick_first(item, [
        "consignee_name", "consignee", "buyer", "buyerName",
        "importer", "importerName"
    ], ""))

    if not shipper and target_name:
        shipper = target_name

    if not consignee and counterparty_name:
        consignee = counterparty_name

    return {
        "customer_id": customer_id,
        "record_type": record_type,
        "query_name": query_name,
        "target_name": target_name,
        "target_url": target_url,
        "counterparty_name": counterparty_name,
        "counterparty_url": counterparty_url,
        "counterparty_country": counterparty_country,
        "bol_number": bol_number,
        "master_bill_of_lading": master_bill,
        "carrier_code": _clean_text(_pick_first(item, ["carrier_code", "carrierCode"], "")),
        "shipment_date": shipment_date,
        "arrival_date": _clean_text(_pick_first(item, ["arrival_date", "arrivalDate"], "")),
        "shipper_name": shipper,
        "consignee_name": consignee,
        "notify_party": _clean_text(_pick_first(item, ["notify_party", "notifyParty"], "")),
        "product_description": product,
        "hs_code": ",".join(item.get("hs_codes") or []) if isinstance(item.get("hs_codes"), list) else _clean_text(_pick_first(item, ["hs_code", "hsCode", "hscode"], "")),
        "quantity": _clean_text(_pick_first(item, ["quantity", "qty"], "")),
        "quantity_unit": _clean_text(_pick_first(item, ["quantity_unit", "quantityUnit"], "")),
        "weight": _clean_text(_pick_first(item, ["weight", "grossWeight", "netWeight"], "")),
        "weight_kg": item.get("weight_kg"),
        "container_count": item.get("container_count"),
        "vessel": _clean_text(_pick_first(item, ["vessel", "vesselName"], "")),
        "origin_port": _clean_text(_pick_first(item, ["origin_port", "originPort", "portOfLoading"], "")),
        "destination_port": _clean_text(_pick_first(item, ["destination_port", "destinationPort", "portOfUnloading"], "")),
        "origin_country": _clean_text(_pick_first(item, ["origin_country", "originCountry", "countryOfOrigin"], "")),
        "destination_country": _clean_text(_pick_first(item, ["destination_country", "destinationCountry"], "")),
        "source_url": _clean_text(_pick_first(item, ["source_url", "sourceUrl"], "")),
        "raw_json": item,
    }


def _top_values(values: list[str], limit: int = 10) -> list[dict[str, Any]]:
    counter: dict[str, int] = {}
    for v in values:
        v = _normalize_name(str(v or ""))
        if not v:
            continue
        counter[v] = counter.get(v, 0) + 1

    return [
        {"name": k, "count": v}
        for k, v in sorted(counter.items(), key=lambda x: x[1], reverse=True)[:limit]
    ]


def _summarize_shipments(items: list[dict[str, Any]]) -> dict[str, Any]:
    buyers = []
    suppliers = []
    products = []
    ports = []
    countries = []
    dates = []

    for item in items:
        buyers.append(item.get("consignee_name") or "")
        suppliers.append(item.get("shipper_name") or "")
        products.append(item.get("product_description") or "")
        ports.append(item.get("destination_port") or "")
        if item.get("origin_port"):
            ports.append(item.get("origin_port") or "")
        countries.append(item.get("destination_country") or "")
        if item.get("origin_country"):
            countries.append(item.get("origin_country") or "")
        if item.get("shipment_date"):
            dates.append(str(item.get("shipment_date")))

    dates = sorted([d for d in dates if d])

    return {
        "shipment_count": len(items),
        "buyer_count": len({x for x in buyers if x}),
        "supplier_count": len({x for x in suppliers if x}),
        "first_shipment_date": dates[0] if dates else "",
        "last_shipment_date": dates[-1] if dates else "",
        "buyers": _top_values(buyers),
        "suppliers": _top_values(suppliers),
        "product_descriptions": _top_values(products),
        "ports": _top_values(ports),
        "countries": _top_values(countries),
    }


def get_customer_for_trade_bol(db: Session, customer_id: int) -> dict[str, Any]:
    row = db.execute(text("""
        SELECT TOP 1
          id,
          company_name,
          customs_query_name,
          company_name_guard_status,
          company_name_confidence,
          domain,
          website
        FROM trade_customers
        WHERE id=:id
        
    """), {"id": customer_id}).mappings().first()

    if not row:
        raise ValueError(f"customer not found: {customer_id}")

    row = dict(row)

    query_name = _normalize_name(row.get("customs_query_name"))

    if not query_name:
        raise ValueError("customs_query_name is empty")

    if row.get("company_name_guard_status") != "customs_ready":
        raise ValueError(f"customer is not customs_ready: {row.get('company_name_guard_status')}")

    return {
        **row,
        "query_name": query_name,
    }


def run_importyeti_bol_for_customer(
    db: Session,
    *,
    customer_id: int,
    max_items: int | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    customer = get_customer_for_trade_bol(db, customer_id)

    token = _env("APIFY_TOKEN")
    actor_id = _env("IMPORTYETI_BOL_ACTOR_ID") or _env("IMPORTYETI_ACTOR_ID")
    timeout = _safe_int(_env("IMPORTYETI_BOL_TIMEOUT"), 180)
    max_items = max_items or _safe_int(_env("IMPORTYETI_BOL_MAX_ITEMS"), 10)

    if not token:
        raise ValueError("APIFY_TOKEN is empty")

    if not actor_id:
        raise ValueError("IMPORTYETI_BOL_ACTOR_ID is empty")

    query_name = customer["query_name"]
    actor_path = urllib.parse.quote(actor_id, safe="~")
    endpoint = f"{APIFY_BASE_URL}/acts/{actor_path}/run-sync-get-dataset-items"

    payload = _build_importyeti_input(query_name, max_items)

    run_id = None

    db.execute(text("""
        INSERT INTO customer_trade_runs
          (customer_id, provider, actor_id, query_name, status, input_json, started_at)
        VALUES
          (:customer_id, 'apify_importyeti', :actor_id, :query_name, :status, :input_json, GETDATE())
    """), {
        "customer_id": customer_id,
        "actor_id": actor_id,
        "query_name": query_name,
        "status": "dry_run" if dry_run else "running",
        "input_json": _json_dumps(payload),
    })
    db.commit()

    run_id = db.execute(text("SELECT LAST_INSERT_ID() AS id")).mappings().first()["id"]

    if dry_run:
        return {
            "success": True,
            "dry_run": True,
            "run_id": run_id,
            "customer": customer,
            "actor_id": actor_id,
            "endpoint": endpoint,
            "payload": payload,
        }

    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(
                endpoint,
                params={
                    "token": token,
                    "format": "json",
                    "clean": "true",
                    "maxItems": max_items,
                },
                json=payload,
            )

        if resp.status_code >= 400:
            err = resp.text[:2000]
            db.execute(text("""
                UPDATE customer_trade_runs
                SET status='failed',
                    error_message=:error_message,
                    finished_at=GETDATE()
                WHERE id=:id
            """), {"id": run_id, "error_message": err})
            db.commit()

            return {
                "success": False,
                "run_id": run_id,
                "status_code": resp.status_code,
                "error": err,
            }

        data = resp.json()

        if isinstance(data, dict) and "items" in data and isinstance(data["items"], list):
            raw_items = data["items"]
        elif isinstance(data, list):
            raw_items = data
        else:
            raw_items = [data]

        normalized_all_items = [
            _normalize_shipment_item(item, customer_id, query_name)
            for item in raw_items
            if isinstance(item, dict)
        ]

        # summary 记录只作为原始摘要参考，不计入真实提单数。
        normalized_items = [
            item for item in normalized_all_items
            if (item.get("record_type") or "").lower() in {"bill_of_lading", "bol", "shipment"}
               or item.get("bol_number")
        ]

        summary = _summarize_shipments(normalized_items)

        db.execute(text("""
            MERGE customer_trade_summary WITH (HOLDLOCK) AS tgt
            USING (SELECT :customer_id AS customer_id,
                          CAST('apify_importyeti' AS nvarchar(50)) AS provider) AS src
               ON tgt.customer_id = src.customer_id AND tgt.provider = src.provider
            WHEN MATCHED THEN UPDATE SET
                tgt.query_name=:query_name,
                tgt.company_name=:company_name,
                tgt.domain=:domain,
                tgt.website=:website,
                tgt.query_status=:query_status,
                tgt.shipment_count=:shipment_count,
                tgt.buyer_count=:buyer_count,
                tgt.supplier_count=:supplier_count,
                tgt.first_shipment_date=:first_shipment_date,
                tgt.last_shipment_date=:last_shipment_date,
                tgt.buyers_json=:buyers_json,
                tgt.suppliers_json=:suppliers_json,
                tgt.product_descriptions_json=:product_descriptions_json,
                tgt.ports_json=:ports_json,
                tgt.countries_json=:countries_json,
                tgt.latest_run_id=:latest_run_id,
                tgt.raw_json=:raw_json,
                tgt.updated_at=GETDATE()
            WHEN NOT MATCHED THEN INSERT
              (
                customer_id, provider, query_name, company_name, domain, website,
                query_status, shipment_count, buyer_count, supplier_count,
                first_shipment_date, last_shipment_date,
                buyers_json, suppliers_json, product_descriptions_json,
                ports_json, countries_json, latest_run_id, raw_json
              )
            VALUES
              (
                :customer_id, 'apify_importyeti', :query_name, :company_name, :domain, :website,
                :query_status, :shipment_count, :buyer_count, :supplier_count,
                :first_shipment_date, :last_shipment_date,
                :buyers_json, :suppliers_json, :product_descriptions_json,
                :ports_json, :countries_json, :latest_run_id, :raw_json
              );
        """), {
            "customer_id": customer_id,
            "query_name": query_name,
            "company_name": customer.get("company_name") or "",
            "domain": customer.get("domain") or "",
            "website": customer.get("website") or "",
            "query_status": "success" if normalized_items else "no_data",
            "shipment_count": summary["shipment_count"],
            "buyer_count": summary["buyer_count"],
            "supplier_count": summary["supplier_count"],
            "first_shipment_date": summary["first_shipment_date"],
            "last_shipment_date": summary["last_shipment_date"],
            "buyers_json": _json_dumps(summary["buyers"]),
            "suppliers_json": _json_dumps(summary["suppliers"]),
            "product_descriptions_json": _json_dumps(summary["product_descriptions"]),
            "ports_json": _json_dumps(summary["ports"]),
            "countries_json": _json_dumps(summary["countries"]),
            "latest_run_id": run_id,
            "raw_json": _json_dumps(raw_items[:20]),
        })
        db.commit()

        summary_row = db.execute(text("""
            SELECT TOP 1 id
            FROM customer_trade_summary
            WHERE customer_id=:customer_id
              AND provider='apify_importyeti'
            
        """), {"customer_id": customer_id}).mappings().first()

        summary_id = summary_row["id"] if summary_row else None

        inserted = 0

        for item in normalized_items:
            raw_hash = _stable_hash({
                "customer_id": customer_id,
                "query_name": query_name,
                "raw": item.get("raw_json"),
            })

            db.execute(text("""
                INSERT INTO customer_trade_shipments
                  (
                    customer_id, summary_id, run_id, provider, record_type, query_name,
                    target_name, target_url,
                    bol_number, master_bill_of_lading, carrier_code,
                    shipment_date, arrival_date,
                    shipper_name, consignee_name, counterparty_name,
                    counterparty_url, counterparty_country, notify_party,
                    product_description, hs_code, quantity, quantity_unit,
                    weight, weight_kg, container_count, vessel,
                    origin_port, destination_port, origin_country, destination_country,
                    source_url, raw_hash, raw_json
                  )
                VALUES
                  (
                    :customer_id, :summary_id, :run_id, 'apify_importyeti', :record_type, :query_name,
                    :target_name, :target_url,
                    :bol_number, :master_bill_of_lading, :carrier_code,
                    :shipment_date, :arrival_date,
                    :shipper_name, :consignee_name, :counterparty_name,
                    :counterparty_url, :counterparty_country, :notify_party,
                    :product_description, :hs_code, :quantity, :quantity_unit,
                    :weight, :weight_kg, :container_count, :vessel,
                    :origin_port, :destination_port, :origin_country, :destination_country,
                    :source_url, :raw_hash, :raw_json
                  )
                WHERE NOT EXISTS (
                    SELECT 1 FROM customer_trade_shipments x WHERE x.raw_hash = :raw_hash
                )
            """), {
                "customer_id": customer_id,
                "summary_id": summary_id,
                "run_id": run_id,
                "query_name": query_name,
                "record_type": item.get("record_type"),
                "target_name": item.get("target_name"),
                "target_url": item.get("target_url"),
                "bol_number": item.get("bol_number"),
                "master_bill_of_lading": item.get("master_bill_of_lading"),
                "carrier_code": item.get("carrier_code"),
                "shipment_date": item.get("shipment_date"),
                "arrival_date": item.get("arrival_date"),
                "shipper_name": item.get("shipper_name"),
                "consignee_name": item.get("consignee_name"),
                "counterparty_name": item.get("counterparty_name"),
                "counterparty_url": item.get("counterparty_url"),
                "counterparty_country": item.get("counterparty_country"),
                "notify_party": item.get("notify_party"),
                "product_description": item.get("product_description"),
                "hs_code": item.get("hs_code"),
                "quantity": item.get("quantity"),
                "quantity_unit": item.get("quantity_unit"),
                "weight": item.get("weight"),
                "weight_kg": item.get("weight_kg"),
                "container_count": item.get("container_count"),
                "vessel": item.get("vessel"),
                "origin_port": item.get("origin_port"),
                "destination_port": item.get("destination_port"),
                "origin_country": item.get("origin_country"),
                "destination_country": item.get("destination_country"),
                "source_url": item.get("source_url"),
                "raw_hash": raw_hash,
                "raw_json": _json_dumps(item.get("raw_json")),
            })
            inserted += 1

        db.execute(text("""
            UPDATE customer_trade_runs
            SET status=:status,
                result_count=:result_count,
                finished_at=GETDATE()
            WHERE id=:id
        """), {
            "id": run_id,
            "status": "success" if normalized_items else "no_data",
            "result_count": len(normalized_items),
        })
        db.commit()

        return {
            "success": True,
            "run_id": run_id,
            "customer_id": customer_id,
            "query_name": query_name,
            "result_count": len(normalized_items),
            "inserted_attempted": inserted,
            "summary": summary,
            "sample_items": normalized_items[:3],
        }

    except Exception as e:
        db.execute(text("""
            UPDATE customer_trade_runs
            SET status='failed',
                error_message=:error_message,
                finished_at=GETDATE()
            WHERE id=:id
        """), {
            "id": run_id,
            "error_message": str(e)[:2000],
        })
        db.commit()

        return {
            "success": False,
            "run_id": run_id,
            "customer_id": customer_id,
            "query_name": query_name,
            "error": str(e),
        }
