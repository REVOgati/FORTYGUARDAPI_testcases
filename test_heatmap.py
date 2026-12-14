import json
import os
import time
from typing import Any

from dotenv import load_dotenv
import requests

SUBMIT_URL = "https://api.fortyguard.com/v1/heatmap"
STATUS_URL_TEMPLATE = "https://api.fortyguard.com/v1/status/{activity_id}"

POLL_INTERVAL_SECONDS = 5
MAX_POLL_ATTEMPTS = 120
REQUEST_TIMEOUT_SECONDS = 30


def get_api_key() -> str:
    load_dotenv()
    api_key = os.getenv("FORTYGUARD_API_KEY", "").strip()
    if not api_key or api_key == "your_actual_api_key_here":
        raise RuntimeError(
            "Missing FORTYGUARD_API_KEY. Set it in your .env file or environment."
        )
    return api_key


def request_json(
    method: str,
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        response = requests.request(
            method=method,
            url=url,
            headers=headers,
            json=payload,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"Network error during {method} {url}: {exc}") from exc

    if not response.ok:
        raise RuntimeError(
            f"HTTP {response.status_code} ({response.reason}) from {method} {url}\n"
            f"Response body: {response.text}"
        )

    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError(
            f"Non-JSON response from {method} {url}: {response.text}"
        ) from exc

    if not isinstance(data, dict):
        raise RuntimeError(f"Unexpected JSON root type: {type(data).__name__}")

    return data


def build_payload() -> dict[str, Any]:
    # Adjust coordinates, date/time, filter_type, and granularity to match
    # the view you are inspecting in the Temperature Dashboard.
    return {
        "polygon_aoi": {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [-74.0170, 40.7050],
                                [-74.0030, 40.7050],
                                [-74.0030, 40.7180],
                                [-74.0170, 40.7180],
                                [-74.0170, 40.7050],
                            ]
                        ],
                    },
                }
            ],
        },
        "date_time": {
            "start_date": "2024-07-15",
            "start_time": "14:00",
            "filter_type": 1,
        },
        "granularity": 100,
    }


def submit_heatmap_task(api_key: str, payload: dict[str, Any]) -> str:
    headers = {
        "api-key": api_key,
        "Content-Type": "application/json",
    }
    body = request_json("POST", SUBMIT_URL, headers=headers, payload=payload)

    data = body.get("data")
    if not isinstance(data, dict) or not data.get("activity_id"):
        raise RuntimeError(
            f"Could not find 'data.activity_id' in submit response:\n{json.dumps(body, indent=2)}"
        )

    return str(data["activity_id"])


def poll_until_done(api_key: str, activity_id: str) -> dict[str, Any]:
    headers = {"api-key": api_key}
    status_url = STATUS_URL_TEMPLATE.format(activity_id=activity_id)

    for attempt in range(1, MAX_POLL_ATTEMPTS + 1):
        body = request_json("GET", status_url, headers=headers)
        status_data = body.get("data")

        if not isinstance(status_data, dict):
            raise RuntimeError(
                f"Unexpected status payload shape:\n{json.dumps(body, indent=2)}"
            )

        raw_status = str(status_data.get("status", "")).strip()
        status_lower = raw_status.lower()
        print(f"[{attempt}/{MAX_POLL_ATTEMPTS}] Status: {raw_status or 'unknown'}")

        if status_lower in ("completed", "succeeded"):
            return body
        if status_lower in ("failed", "error"):
            raise RuntimeError(
                f"Task failed ({raw_status}). Full payload:\n{json.dumps(body, indent=2)}"
            )

        time.sleep(POLL_INTERVAL_SECONDS)

    raise TimeoutError(
        f"Task {activity_id} did not finish after {MAX_POLL_ATTEMPTS * POLL_INTERVAL_SECONDS}s."
    )


def main() -> None:
    payload = build_payload()
    api_key = get_api_key()

    activity_id = submit_heatmap_task(api_key=api_key, payload=payload)
    print(f"Submitted task. Activity ID: {activity_id}")

    final_payload = poll_until_done(api_key=api_key, activity_id=activity_id)
    print("\nFinal status payload:")
    print(json.dumps(final_payload, indent=2))


if __name__ == "__main__":
    main()
