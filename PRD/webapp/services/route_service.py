"""Google Routes API integration."""
import os

import requests


ROUTES_API_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
SYDNEY_CBD_ADDRESS = "Sydney CBD, NSW 2000, Australia"
SUPPORTED_TRAVEL_MODES = {"DRIVE", "WALK", "BICYCLE", "TRANSIT"}


class RouteApiError(Exception):
    """An error suitable for returning from the route API proxy."""

    def __init__(self, message, status_code=502):
        super().__init__(message)
        self.status_code = status_code


def _validate_address(value, label):
    address = str(value or "").strip()
    if len(address) < 3 or len(address) > 250:
        raise RouteApiError(
            f"Enter a {label} address between 3 and 250 characters.",
            status_code=400,
        )
    return address


def _get_localized_text(value):
    if not isinstance(value, dict):
        return None
    return value.get("text")


def _normalize_transit_steps(route):
    steps = []
    for leg in route.get("legs") or []:
        for step in leg.get("steps") or []:
            mode = step.get("travelMode")
            if mode not in {"WALK", "TRANSIT"}:
                continue

            transit = step.get("transitDetails") or {}
            stop_details = transit.get("stopDetails") or {}
            transit_values = transit.get("localizedValues") or {}
            transit_line = transit.get("transitLine") or {}
            vehicle = transit_line.get("vehicle") or {}
            localized_values = step.get("localizedValues") or {}
            navigation = step.get("navigationInstruction") or {}

            departure_stop = stop_details.get("departureStop") or {}
            arrival_stop = stop_details.get("arrivalStop") or {}
            departure_time = transit_values.get("departureTime") or {}
            arrival_time = transit_values.get("arrivalTime") or {}

            line_name = (
                transit_line.get("nameShort")
                or transit_line.get("name")
                or transit.get("headsign")
            )
            vehicle_name = (
                vehicle.get("name", {}).get("text")
                if isinstance(vehicle.get("name"), dict)
                else vehicle.get("name")
            )

            steps.append({
                "mode": mode,
                "instruction": navigation.get("instructions"),
                "polyline": (
                    step.get("polyline") or {}
                ).get("encodedPolyline"),
                "distanceMeters": step.get("distanceMeters"),
                "distanceText": _get_localized_text(localized_values.get("distance")),
                "duration": step.get("staticDuration"),
                "durationText": _get_localized_text(
                    localized_values.get("staticDuration")
                ),
                "line": line_name,
                "vehicle": vehicle_name or vehicle.get("type"),
                "headsign": transit.get("headsign"),
                "departureStop": departure_stop.get("name"),
                "arrivalStop": arrival_stop.get("name"),
                "departureTime": _get_localized_text(departure_time.get("time")),
                "arrivalTime": _get_localized_text(arrival_time.get("time")),
                "stopCount": transit.get("stopCount"),
            })
    return steps


def calculate_route(origin, destination=SYDNEY_CBD_ADDRESS, travel_mode="DRIVE"):
    api_key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    if not api_key:
        raise RouteApiError(
            "Google Maps API key is not configured. Set GOOGLE_MAPS_API_KEY on the server.",
            status_code=503,
        )

    origin = _validate_address(origin, "starting")
    destination = _validate_address(destination, "destination")

    travel_mode = str(travel_mode or "DRIVE").upper()
    if travel_mode not in SUPPORTED_TRAVEL_MODES:
        raise RouteApiError("Unsupported travel mode.", status_code=400)

    payload = {
        "origin": {"address": origin},
        "destination": {"address": destination},
        "travelMode": travel_mode,
        "units": "METRIC",
        "languageCode": "en-AU",
        "computeAlternativeRoutes": False,
    }
    if travel_mode == "DRIVE":
        payload["routingPreference"] = "TRAFFIC_AWARE"

    field_mask = (
        "routes.duration,routes.distanceMeters,"
        "routes.polyline.encodedPolyline,routes.viewport"
    )
    if travel_mode == "TRANSIT":
        field_mask += (
            ",routes.legs.steps.travelMode"
            ",routes.legs.steps.distanceMeters"
            ",routes.legs.steps.staticDuration"
            ",routes.legs.steps.localizedValues"
            ",routes.legs.steps.navigationInstruction"
            ",routes.legs.steps.transitDetails"
            ",routes.legs.steps.polyline.encodedPolyline"
        )

    try:
        response = requests.post(
            ROUTES_API_URL,
            headers={
                "Content-Type": "application/json",
                "X-Goog-Api-Key": api_key,
                "X-Goog-FieldMask": field_mask,
            },
            json=payload,
            timeout=15,
        )
    except requests.Timeout as exc:
        raise RouteApiError("Google Routes API timed out. Please try again.") from exc
    except requests.RequestException as exc:
        raise RouteApiError("Google Routes API is currently unavailable.") from exc

    if not response.ok:
        try:
            message = response.json().get("error", {}).get("message")
        except (ValueError, AttributeError):
            message = None
        raise RouteApiError(
            message or f"Google Routes API request failed ({response.status_code})."
        )

    try:
        body = response.json()
    except ValueError as exc:
        raise RouteApiError("Google Routes API returned an invalid response.") from exc

    routes = body.get("routes") or []
    if not routes:
        raise RouteApiError("No route was found for that address.", status_code=404)

    route = routes[0]
    if not route.get("polyline", {}).get("encodedPolyline"):
        raise RouteApiError("Google Routes API returned a route without map geometry.")

    result = {
        "origin": origin,
        "destination": destination,
        "travelMode": travel_mode,
        "distanceMeters": route.get("distanceMeters"),
        "duration": route.get("duration"),
        "polyline": route["polyline"]["encodedPolyline"],
        "viewport": route.get("viewport"),
    }
    if travel_mode == "TRANSIT":
        result["steps"] = _normalize_transit_steps(route)
    return result
