(function () {
    "use strict";

    const form = document.getElementById("route-form");
    const originInput = document.getElementById("origin");
    const destinationInput = document.getElementById("destination");
    const travelModeInput = document.getElementById("travel-mode");
    const message = document.getElementById("route-message");
    const results = document.getElementById("route-results");
    const distance = document.getElementById("route-distance");
    const duration = document.getElementById("route-duration");
    const destination = document.getElementById("route-destination");
    const transitBreakdown = document.getElementById("transit-breakdown");
    const transitSteps = document.getElementById("transit-steps");
    const routeLegend = document.getElementById("route-legend");
    const submitButton = form.querySelector("button[type='submit']");
    const emptyState = document.getElementById("map-empty");
    let routeLayer = null;
    let endpointMarkers = null;
    let stepLayers = [];

    const map = L.map("route-map", { zoomControl: false })
        .setView([-33.8688, 151.2093], 11);
    L.control.zoom({ position: "bottomleft" }).addTo(map);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    function decodePolyline(encoded) {
        const coordinates = [];
        let index = 0;
        let latitude = 0;
        let longitude = 0;

        while (index < encoded.length) {
            let byte;
            let shift = 0;
            let result = 0;
            do {
                byte = encoded.charCodeAt(index++) - 63;
                result |= (byte & 0x1f) << shift;
                shift += 5;
            } while (byte >= 0x20);
            latitude += (result & 1) ? ~(result >> 1) : (result >> 1);

            shift = 0;
            result = 0;
            do {
                byte = encoded.charCodeAt(index++) - 63;
                result |= (byte & 0x1f) << shift;
                shift += 5;
            } while (byte >= 0x20);
            longitude += (result & 1) ? ~(result >> 1) : (result >> 1);

            coordinates.push([latitude / 1e5, longitude / 1e5]);
        }
        return coordinates;
    }

    function formatDistance(metres) {
        if (!Number.isFinite(metres)) return "-";
        if (metres < 1000) return `${Math.round(metres)} m`;
        return `${(metres / 1000).toFixed(1)} km`;
    }

    function formatDuration(value) {
        const totalSeconds = Number.parseInt(String(value).replace("s", ""), 10);
        if (!Number.isFinite(totalSeconds)) return "-";
        const hours = Math.floor(totalSeconds / 3600);
        const minutes = Math.round((totalSeconds % 3600) / 60);
        if (hours && minutes) return `${hours} hr ${minutes} min`;
        if (hours) return `${hours} hr`;
        return `${minutes} min`;
    }

    function setLoading(isLoading) {
        submitButton.disabled = isLoading;
        submitButton.classList.toggle("is-loading", isLoading);
        submitButton.querySelector(".button-label").textContent =
            isLoading ? "Calculating..." : "Calculate route";
    }

    function hydrateRouteInputsFromQuery() {
        const params = new URLSearchParams(window.location.search);
        const originFromQuery = params.get("origin");
        const destinationFromQuery = params.get("destination");
        const clearDestination = params.get("clearDestination");
        if (originFromQuery && originFromQuery.trim()) {
            originInput.value = originFromQuery.trim();
        }
        if (destinationFromQuery !== null) {
            destinationInput.value = destinationFromQuery.trim();
        } else if (clearDestination === "1" || clearDestination === "true") {
            destinationInput.value = "";
        }
    }

    function appendText(parent, className, text) {
        if (!text) return;
        const element = document.createElement("span");
        element.className = className;
        element.textContent = text;
        parent.appendChild(element);
    }

    function renderTransitSteps(steps) {
        transitSteps.replaceChildren();
        if (!steps.length) {
            appendText(
                transitSteps,
                "transit-empty",
                "No walking or public transport step details were returned."
            );
            transitBreakdown.hidden = false;
            return;
        }

        steps.forEach(function (step, index) {
            const item = document.createElement("li");
            const isTransit = step.mode === "TRANSIT";
            item.className = `transit-step ${isTransit ? "is-transit" : "is-walking"}`;

            const marker = document.createElement("span");
            marker.className = "transit-step-marker";
            marker.textContent = isTransit ? "T" : "W";
            marker.setAttribute("aria-label", isTransit ? "Transit" : "Walking");

            const content = document.createElement("div");
            content.className = "transit-step-content";
            const title = document.createElement("strong");
            if (isTransit) {
                title.textContent = [step.vehicle, step.line].filter(Boolean).join(" ")
                    || "Public transport";
            } else {
                title.textContent = "Walk";
            }
            content.appendChild(title);

            appendText(
                content,
                "transit-step-route",
                step.departureStop && step.arrivalStop
                    ? `${step.departureStop} → ${step.arrivalStop}`
                    : step.instruction
            );
            appendText(
                content,
                "transit-step-detail",
                [
                    step.departureTime && step.arrivalTime
                        ? `${step.departureTime}–${step.arrivalTime}`
                        : null,
                    step.durationText || formatDuration(step.duration),
                    step.distanceText || formatDistance(step.distanceMeters),
                    step.stopCount ? `${step.stopCount} stops` : null,
                    step.headsign ? `Towards ${step.headsign}` : null,
                ].filter(Boolean).join(" · ")
            );

            item.append(marker, content);
            item.dataset.stepIndex = String(index);
            item.addEventListener("click", function () {
                const layer = stepLayers[index];
                if (!layer) return;
                map.fitBounds(layer.getBounds(), { padding: [55, 55], maxZoom: 16 });
                layer.openPopup();
            });
            transitSteps.appendChild(item);
        });
        transitBreakdown.hidden = false;
    }

    function transitStepTitle(step) {
        if (step.mode === "WALK") return "Walk";
        return [step.vehicle, step.line].filter(Boolean).join(" ")
            || "Public transport";
    }

    function createStepPopup(step) {
        const popup = document.createElement("div");
        const title = document.createElement("strong");
        title.textContent = transitStepTitle(step);
        popup.appendChild(title);
        appendText(
            popup,
            "transit-step-route",
            step.departureStop && step.arrivalStop
                ? `${step.departureStop} → ${step.arrivalStop}`
                : step.instruction
        );
        appendText(
            popup,
            "transit-step-detail",
            [
                step.durationText || formatDuration(step.duration),
                step.distanceText || formatDistance(step.distanceMeters),
                step.stopCount ? `${step.stopCount} stops` : null,
            ].filter(Boolean).join(" · ")
        );
        return popup;
    }

    function drawTransitRoute(route, overviewCoordinates) {
        stepLayers = [];
        const renderedSteps = [];
        route.steps.forEach(function (step, index) {
            if (!step.polyline) return;
            const coordinates = decodePolyline(step.polyline);
            if (!coordinates.length) return;
            const isTransit = step.mode === "TRANSIT";
            const layer = L.polyline(coordinates, {
                color: isTransit ? "#2563eb" : "#f59e0b",
                weight: isTransit ? 7 : 5,
                opacity: 0.95,
                dashArray: isTransit ? null : "8 10",
                lineCap: "round",
            }).bindPopup(createStepPopup(step));
            renderedSteps.push(layer);
            stepLayers[index] = layer;
        });

        routeLayer = L.featureGroup([
            L.polyline(overviewCoordinates, {
                color: "#fff",
                weight: 10,
                opacity: 0.85,
            }),
            ...renderedSteps,
        ]).addTo(map);
        routeLegend.hidden = false;
    }

    function showRoute(route) {
        const coordinates = decodePolyline(route.polyline);
        if (routeLayer) map.removeLayer(routeLayer);
        if (endpointMarkers) map.removeLayer(endpointMarkers);

        routeLegend.hidden = true;
        stepLayers = [];
        if (route.travelMode === "TRANSIT" && (route.steps || []).some(
            function (step) { return step.polyline; }
        )) {
            drawTransitRoute(route, coordinates);
        } else {
            routeLayer = L.polyline(coordinates, {
                color: "#2563eb",
                weight: 6,
                opacity: 0.92,
                lineCap: "round",
            }).addTo(map);
        }

        const start = coordinates[0];
        const end = coordinates[coordinates.length - 1];
        endpointMarkers = L.layerGroup([
            L.circleMarker(start, {
                radius: 8,
                color: "#fff",
                weight: 3,
                fillColor: "#16a34a",
                fillOpacity: 1,
            }).bindPopup(route.origin),
            L.circleMarker(end, {
                radius: 8,
                color: "#fff",
                weight: 3,
                fillColor: "#dc2626",
                fillOpacity: 1,
            }).bindPopup(route.destination),
        ]).addTo(map);

        map.fitBounds(routeLayer.getBounds(), { padding: [45, 45] });
        distance.textContent = formatDistance(route.distanceMeters);
        duration.textContent = formatDuration(route.duration);
        destination.textContent = route.destination;
        results.hidden = false;
        emptyState.hidden = true;
        if (route.travelMode === "TRANSIT") {
            renderTransitSteps(route.steps || []);
        } else {
            transitBreakdown.hidden = true;
        }
    }

    hydrateRouteInputsFromQuery();

    form.addEventListener("submit", async function (event) {
        event.preventDefault();
        message.textContent = "";
        results.hidden = true;
        transitBreakdown.hidden = true;
        transitSteps.replaceChildren();
        routeLegend.hidden = true;
        setLoading(true);

        try {
            const response = await fetch("/api/routes/calculate", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    origin: originInput.value.trim(),
                    destination: destinationInput.value.trim(),
                    travelMode: travelModeInput.value,
                }),
            });
            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.error || "Unable to calculate a route.");
            }
            showRoute(data);
        } catch (error) {
            message.textContent = error.message;
        } finally {
            setLoading(false);
        }
    });
}());
