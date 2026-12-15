import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
from typing import Any

from dotenv import load_dotenv
import requests

SUBMIT_URL = "https://api.fortyguard.com/v1/heatmap"
STATUS_URL_TEMPLATE = "https://api.fortyguard.com/v1/status/{activity_id}"

POLL_INTERVAL_SECONDS = 5
MAX_POLL_ATTEMPTS = 120
REQUEST_TIMEOUT_SECONDS = 30
DEFAULT_OUTPUT_PATH = Path("heatmap_output.json")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Submit a FortyGuard heatmap job, poll until done, and save JSON."
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help=f"Output JSON file path (default: {DEFAULT_OUTPUT_PATH} or OUTPUT_FILE env var).",
    )
    return parser.parse_args()


def resolve_output_path(cli_output: Path | None) -> Path:
    if cli_output is not None:
        return cli_output
    env_output = os.getenv("OUTPUT_FILE", "").strip()
    return Path(env_output) if env_output else DEFAULT_OUTPUT_PATH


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
    # Downtown Austin, TX (~1.5 km x 1.5 km box)
    # GeoJSON order is [longitude, latitude], and the ring closes at the end.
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
                                [-97.7520, 30.2620],
                                [-97.7350, 30.2620],
                                [-97.7350, 30.2750],
                                [-97.7520, 30.2750],
                                [-97.7520, 30.2620],
                            ]
                        ],
                    },
                }
            ],
        },
        "date_time": {
            "start_date": "2026-12-13",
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


def write_output_file(
    output_path: Path,
    activity_id: str,
    request_payload: dict[str, Any],
    final_payload: dict[str, Any],
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "saved_at_utc": datetime.now(timezone.utc).isoformat(),
        "activity_id": activity_id,
        "request_payload": request_payload,
        "response": final_payload,
    }
    output_path.write_text(json.dumps(record, indent=2), encoding="utf-8")


def main() -> None:
    args = parse_args()
    output_path = resolve_output_path(args.output)

    payload = build_payload()
    api_key = get_api_key()

    activity_id = submit_heatmap_task(api_key=api_key, payload=payload)
    print(f"Submitted task. Activity ID: {activity_id}")

    final_payload = poll_until_done(api_key=api_key, activity_id=activity_id)
    write_output_file(
        output_path=output_path,
        activity_id=activity_id,
        request_payload=payload,
        final_payload=final_payload,
    )
    print(f"Saved output to {output_path.resolve()}")


if __name__ == "__main__":
    main()