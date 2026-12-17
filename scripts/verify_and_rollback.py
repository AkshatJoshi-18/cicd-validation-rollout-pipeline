#!/usr/bin/env python3
"""Automated health-check verifier and zero-downtime rollback controller.

Polls a deployed service's /api/v1/health endpoint with configurable retries and
timeouts. If the new release fails verification, automatically rolls back to
the previous known-good container image tag, re-verifies health, and writes a
clear status report.

Exit codes:
  0 -> Rollout SUCCESS (target release passed health checks)
  1 -> Rollout FAILED, automatic rollback SUCCEEDED (previous release healthy)
  2 -> Critical FAILURE (no rollback target or rollback itself failed health checks)
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class HealthAttempt:
    """Single health check polling observation."""

    attempt: int
    timestamp: str
    http_status: int | None
    healthy: bool
    detail: str
    payload: dict[str, Any] | None = None


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def check_health_once(url: str, timeout: float) -> tuple[bool, int | None, str, dict[str, Any] | None]:
    """Query the health endpoint once and validate HTTP 200 + status == 'healthy'."""
    req = urllib.request.Request(url, headers={"Accept": "application/json"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status_code = resp.getcode()
            raw_body = resp.read().decode("utf-8", errors="replace")
            payload = _parse_json(raw_body)
            if status_code == 200 and isinstance(payload, dict) and payload.get("status") == "healthy":
                return True, status_code, "Service reported healthy", payload
            return False, status_code, f"Unexpected health payload: {raw_body}", payload
    except urllib.error.HTTPError as exc:
        raw_body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        payload = _parse_json(raw_body)
        return False, exc.code, f"HTTP {exc.code}: {raw_body or exc.reason}", payload
    except urllib.error.URLError as exc:
        return False, None, f"Connection error: {exc.reason}", None
    except Exception as exc:  # noqa: BLE001
        return False, None, f"Unexpected error: {exc}", None


def _parse_json(raw: str) -> dict[str, Any] | None:
    """Parse JSON safely, returning None if invalid or non-object."""
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def poll_health(
    url: str,
    retries: int,
    interval: float,
    timeout: float,
    initial_delay: float,
    phase_label: str,
) -> tuple[bool, list[HealthAttempt]]:
    """Poll health URL up to `retries` times until healthy or exhausted."""
    attempts: list[HealthAttempt] = []
    if initial_delay > 0:
        print(f"[{phase_label}] Waiting {initial_delay:.1f}s before polling {url}...")
        time.sleep(initial_delay)

    for attempt_num in range(1, retries + 1):
        healthy, http_status, detail, payload = check_health_once(url, timeout)
        record = HealthAttempt(
            attempt=attempt_num,
            timestamp=utc_now_iso(),
            http_status=http_status,
            healthy=healthy,
            detail=detail,
            payload=payload,
        )
        attempts.append(record)

        status_label = "PASS" if healthy else "FAIL"
        print(
            f"[{phase_label}] Attempt {attempt_num}/{retries}: {status_label} "
            f"(HTTP={http_status if http_status is not None else 'N/A'}) - {detail}"
        )

        if healthy:
            return True, attempts

        if attempt_num < retries:
            time.sleep(interval)

    return False, attempts


def resolve_previous_image(previous_image: str, previous_image_file: str) -> str:
    """Resolve the previous known-good image tag from CLI argument or file."""
    if previous_image and previous_image.strip():
        return previous_image.strip()
    if previous_image_file:
        path = Path(previous_image_file)
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    return ""


def execute_docker_rollback(
    previous_image: str,
    container_name: str,
    host_port: int,
    app_port: int,
    app_env: str,
    app_name: str,
    docker_network: str,
) -> tuple[bool, str]:
    """Replace the unhealthy Docker container with the previous known-good image."""
    print(f"[ROLLBACK] Stopping failed container '{container_name}'...")
    subprocess.run(
        ["docker", "rm", "-f", container_name],
        check=False,
        capture_output=True,
        text=True,
    )

    version_tag = previous_image.rsplit(":", 1)[-1] if ":" in previous_image else "rollback"
    cmd = [
        "docker",
        "run",
        "-d",
        "--name",
        container_name,
        "--restart",
        "unless-stopped",
        "-p",
        f"{host_port}:{app_port}",
        "-e",
        f"APP_NAME={app_name}",
        "-e",
        f"APP_VERSION={version_tag}",
        "-e",
        f"APP_ENV={app_env}",
        "-e",
        "SIMULATE_FAILURE=false",
    ]
    if docker_network:
        cmd.extend(["--network", docker_network])
    cmd.append(previous_image)

    print(f"[ROLLBACK] Starting previous known-good image '{previous_image}'...")
    result = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        return False, f"docker run failed (rc={result.returncode}): {result.stderr.strip()}"
    return True, f"Container '{container_name}' restored with image '{previous_image}'"


def execute_custom_rollback(rollback_cmd: str) -> tuple[bool, str]:
    """Run an external rollback command (such as an Ansible rollback playbook)."""
    print(f"[ROLLBACK] Executing rollback command: {rollback_cmd}")
    env = os.environ.copy()
    result = subprocess.run(
        shlex.split(rollback_cmd),
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    if result.returncode != 0:
        return (
            False,
            f"Rollback command failed (rc={result.returncode}): {result.stderr.strip() or result.stdout.strip()}",
        )
    return True, "Custom rollback command completed successfully"


def write_report(report_path: str, report: dict[str, Any]) -> None:
    """Persist structured verification and rollback report to JSON."""
    if not report_path:
        return
    path = Path(report_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"[REPORT] Wrote rollout verification report to {path}")


def print_summary(report: dict[str, Any]) -> None:
    """Print a human-readable summary banner to stdout."""
    print("\n" + "=" * 70)
    print(f"ROLLOUT STATUS      : {report['final_status']}")
    print(f"ENVIRONMENT         : {report['app_environment']}")
    print(f"TARGET IMAGE        : {report['target_image']}")
    print(f"PREVIOUS IMAGE      : {report['previous_image'] or 'N/A'}")
    print(f"HEALTH URL          : {report['health_url']}")
    print(f"ROLLBACK TRIGGERED  : {report['rollback_triggered']}")
    if report["rollback_detail"]:
        print(f"ROLLBACK DETAIL     : {report['rollback_detail']}")
    print(f"COMPLETED AT (UTC)  : {report['completed_at']}")
    print("=" * 70)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Poll service /api/v1/health and automatically roll back on failure."
    )
    parser.add_argument("--health-url", required=True, help="Full URL to /api/v1/health endpoint")
    parser.add_argument("--target-image", required=True, help="Newly deployed container image tag")
    parser.add_argument("--previous-image", default="", help="Previous known-good image tag")
    parser.add_argument(
        "--previous-image-file",
        default="",
        help="Optional file containing the previous known-good image tag",
    )
    parser.add_argument("--container-name", default="cicd-rollout-app", help="Docker container name")
    parser.add_argument("--host-port", type=int, default=8080, help="Host port mapped to container")
    parser.add_argument("--app-port", type=int, default=8080, help="Container application port")
    parser.add_argument("--app-env", default="stage", help="Application environment label")
    parser.add_argument("--app-name", default="cicd-validation-rollout-api", help="Application name")
    parser.add_argument("--docker-network", default="", help="Optional Docker network name")
    parser.add_argument(
        "--rollback-mode",
        choices=["docker", "command"],
        default="docker",
        help="Rollback execution strategy when --rollback-cmd is not set",
    )
    parser.add_argument(
        "--rollback-cmd",
        default="",
        help="Optional custom shell command to execute rollback (overrides --rollback-mode)",
    )
    parser.add_argument("--retries", type=int, default=8, help="Health check polling attempts")
    parser.add_argument("--interval", type=float, default=2.0, help="Seconds between retries")
    parser.add_argument("--timeout", type=float, default=3.0, help="HTTP request timeout in seconds")
    parser.add_argument("--initial-delay", type=float, default=1.0, help="Initial wait before first check")
    parser.add_argument("--report-path", default="", help="Optional JSON report output file path")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run health verification and trigger automated rollback if needed."""
    args = parse_args(argv)
    started_at = utc_now_iso()
    previous_image = resolve_previous_image(args.previous_image, args.previous_image_file)

    print(f"[VERIFY] Starting rollout verification for '{args.target_image}' at {args.health_url}")
    passed, rollout_attempts = poll_health(
        url=args.health_url,
        retries=args.retries,
        interval=args.interval,
        timeout=args.timeout,
        initial_delay=args.initial_delay,
        phase_label="VERIFY",
    )

    report: dict[str, Any] = {
        "final_status": "SUCCESS",
        "app_environment": args.app_env,
        "target_image": args.target_image,
        "previous_image": previous_image,
        "health_url": args.health_url,
        "started_at": started_at,
        "completed_at": "",
        "rollback_triggered": False,
        "rollback_detail": "",
        "verification_attempts": [asdict(item) for item in rollout_attempts],
        "rollback_verification_attempts": [],
    }

    if passed:
        report["completed_at"] = utc_now_iso()
        write_report(args.report_path, report)
        print_summary(report)
        return 0

    print(f"\n[ALERT] Health check failed for '{args.target_image}'. Initiating automated rollback...")
    report["rollback_triggered"] = True

    if not previous_image and not args.rollback_cmd:
        report["final_status"] = "ROLLBACK_FAILED"
        report["rollback_detail"] = "No previous known-good image tag or rollback command available."
        report["completed_at"] = utc_now_iso()
        write_report(args.report_path, report)
        print_summary(report)
        return 2

    if args.rollback_cmd:
        rb_ok, rb_detail = execute_custom_rollback(args.rollback_cmd)
    else:
        rb_ok, rb_detail = execute_docker_rollback(
            previous_image=previous_image,
            container_name=args.container_name,
            host_port=args.host_port,
            app_port=args.app_port,
            app_env=args.app_env,
            app_name=args.app_name,
            docker_network=args.docker_network,
        )

    if not rb_ok:
        report["final_status"] = "ROLLBACK_FAILED"
        report["rollback_detail"] = rb_detail
        report["completed_at"] = utc_now_iso()
        write_report(args.report_path, report)
        print_summary(report)
        return 2

    print("[ROLLBACK] Re-verifying /api/v1/health after rollback...")
    rb_healthy, rb_attempts = poll_health(
        url=args.health_url,
        retries=args.retries,
        interval=args.interval,
        timeout=args.timeout,
        initial_delay=args.initial_delay,
        phase_label="ROLLBACK-VERIFY",
    )
    report["rollback_verification_attempts"] = [asdict(item) for item in rb_attempts]

    if rb_healthy:
        report["final_status"] = "ROLLED_BACK"
        report["rollback_detail"] = (
            f"{rb_detail}. Service recovered and passed post-rollback health verification."
        )
        report["completed_at"] = utc_now_iso()
        write_report(args.report_path, report)
        print_summary(report)
        return 1

    report["final_status"] = "ROLLBACK_FAILED"
    report["rollback_detail"] = f"{rb_detail}, but post-rollback health check still failed."
    report["completed_at"] = utc_now_iso()
    write_report(args.report_path, report)
    print_summary(report)
    return 2


if __name__ == "__main__":
    sys.exit(main())
