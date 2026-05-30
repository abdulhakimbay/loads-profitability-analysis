from __future__ import annotations

import json
from typing import Any


def safe_get(data: Any, *path: Any, default: Any = None) -> Any:
    current = data
    for key in path:
        if isinstance(current, dict):
            current = current.get(key, default)
        elif isinstance(current, list) and isinstance(key, int):
            if 0 <= key < len(current):
                current = current[key]
            else:
                return default
        else:
            return default
        if current is None:
            return default
    return current


def _extract_vehicle_rollups(vehicles: Any) -> dict[str, Any]:
    vehicles = vehicles if isinstance(vehicles, list) else []
    first_vehicle = vehicles[0] if vehicles else {}
    vehicle_types = sorted({str(item.get("type")) for item in vehicles if item.get("type") is not None})
    vehicle_makes = sorted({str(item.get("make")) for item in vehicles if item.get("make") is not None})

    return {
        "vehicle_make": first_vehicle.get("make"),
        "vehicle_model": first_vehicle.get("model"),
        "vehicle_year": first_vehicle.get("year"),
        "vehicle_type": first_vehicle.get("type"),
        "is_inoperable": first_vehicle.get("is_inoperable"),
        "requires_enclosed_trailer": first_vehicle.get("requires_enclosed_trailer"),
        "vehicles_count_in_json": len(vehicles),
        "vehicle_types_list": json.dumps(vehicle_types),
        "vehicle_makes_list": json.dumps(vehicle_makes),
        "has_inoperable_vehicle": any(bool(item.get("is_inoperable")) for item in vehicles),
        "requires_enclosed_any": any(bool(item.get("requires_enclosed_trailer")) for item in vehicles),
    }


def parse_raw_json(raw_json: str) -> dict[str, Any] | None:
    try:
        payload = json.loads(raw_json)
    except (TypeError, json.JSONDecodeError):
        return None

    load = payload.get("load") or {}
    pickup = safe_get(load, "pickup", default={}) or {}
    pickup_venue = safe_get(pickup, "venue", default={}) or {}
    delivery = safe_get(load, "delivery", default={}) or {}
    delivery_venue = safe_get(delivery, "venue", default={}) or {}
    payment = safe_get(load, "payment", default={}) or {}
    carrier_access = safe_get(load, "carrier_access", default={}) or {}
    vehicles = load.get("vehicles") or []

    parsed = {
        "raw_guid": load.get("guid"),
        "posting_guid": load.get("posting_guid"),
        "status": load.get("status"),
        "load_created_at": load.get("created_at"),
        "load_changed_at": load.get("changed_at"),
        "posted_to_loadboard_at": load.get("posted_to_loadboard_at"),
        "unposted_at": load.get("unposted_at"),
        "price_load": load.get("price"),
        "distance_meters": load.get("distance_meters"),
        "price_per_km": load.get("price_per_km"),
        "vehicle_count": load.get("vehicle_count"),
        "carrier_opened_count": load.get("carrier_opened_count"),
        "transport_type": load.get("transport_type"),
        "pickup_city": pickup_venue.get("city"),
        "pickup_state": pickup_venue.get("state"),
        "pickup_zip": pickup_venue.get("zip"),
        "pickup_business_type": pickup_venue.get("business_type"),
        "pickup_metro_area": pickup_venue.get("metro_area"),
        "pickup_scheduled_at_json": pickup.get("scheduled_at"),
        "pickup_scheduled_ends_at_json": pickup.get("scheduled_ends_at"),
        "pickup_date_type_json": pickup.get("date_type"),
        "delivery_city": delivery_venue.get("city"),
        "delivery_state": delivery_venue.get("state"),
        "delivery_zip": delivery_venue.get("zip"),
        "delivery_business_type": delivery_venue.get("business_type"),
        "delivery_metro_area": delivery_venue.get("metro_area"),
        "delivery_scheduled_at_json": delivery.get("scheduled_at"),
        "delivery_scheduled_ends_at_json": delivery.get("scheduled_ends_at"),
        "delivery_date_type_json": delivery.get("date_type"),
        "payment_terms": payment.get("terms"),
        "payment_method": payment.get("method"),
        "can_book": carrier_access.get("can_book"),
        "can_request": carrier_access.get("can_request"),
        "is_approved_by_shipper": carrier_access.get("is_approved_by_shipper"),
        "is_ach_payment_required": carrier_access.get("is_ach_payment_required"),
        "is_certificate_required": carrier_access.get("is_certificate_required"),
        "is_search_along_route": load.get("is_search_along_route"),
        "hide_vehicle_info": load.get("hide_vehicle_info"),
        "is_posted_to_private_loadboard": load.get("is_posted_to_private_loadboard"),
        "is_restricted": load.get("is_restricted"),
    }
    parsed.update(_extract_vehicle_rollups(vehicles))
    return parsed

