"""Google Routes demo API routes."""
from flask import Blueprint, jsonify, request

from services.route_service import (
    SYDNEY_CBD_ADDRESS,
    RouteApiError,
    calculate_route,
)

routes_bp = Blueprint("routes", __name__)


@routes_bp.route("/api/routes/to-sydney-cbd", methods=["POST"])
@routes_bp.route("/api/routes/calculate", methods=["POST"])
def calculate_map_route():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Send a JSON body with origin and destination addresses."}), 400

    try:
        route = calculate_route(
            origin=payload.get("origin"),
            destination=payload.get("destination", SYDNEY_CBD_ADDRESS),
            travel_mode=payload.get("travelMode", "DRIVE"),
        )
    except RouteApiError as exc:
        return jsonify({"error": str(exc)}), exc.status_code

    return jsonify(route)
