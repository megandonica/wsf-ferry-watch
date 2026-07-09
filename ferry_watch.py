"""Washington State Ferries reservation availability watcher.

This script is designed for GitHub Actions. It checks a configured WSF
reservation/search page or data endpoint, looks for target sailing times that
appear available, and sends an email alert.

Important: this does not auto-book reservations or bypass WSDOT's waiting room.
You must make the reservation yourself after receiving the alert.
"""
from __future__ import annotations

import json
import os
import re
import smtplib
import sys
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import requests
import yaml
from bs4 import BeautifulSoup

STATE_FILE = Path(".last_alerted.json")
CONFIG_FILE = Path("config.yaml")


@dataclass(frozen=True)
class Config:
    route: str
    travel_date: str
    vehicle: str
    target_times: list[str]
    alert_email: str
    booking_url: str
    check_url: str | None


def load_config() -> Config:
    raw = yaml.safe_load(CONFIG_FILE.read_text())
    return Config(
        route=raw["route"],
        travel_date=str(raw["travel_date"]),
        vehicle=raw["vehicle"],
        target_times=list(raw["target_times"]),
        alert_email=raw["alert_email"],
        booking_url=raw["booking_url"],
        check_url=os.getenv("WSF_CHECK_URL"),
    )


def normalize_time(value: str) -> str:
    value = value.strip().upper().replace(".", "")
    value = re.sub(r"\s+", " ", value)
    value = value.replace("A M", "AM").replace("P M", "PM")
    return value


def fetch_page(url: str) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 ferry-availability-alert personal monitor",
        "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
    }
    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    return response.text


def extract_availability_from_json(data: Any, target_times: list[str]) -> list[str]:
    """Best-effort parser for JSON-ish data endpoints.

    It scans objects for time-looking fields and availability-looking fields.
    This keeps the app adaptable if WSDOT changes field names or if you point
    WSF_CHECK_URL at a JSON endpoint you discover from the reservation page.
    """
    targets = {normalize_time(t) for t in target_times}
    hits: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            joined = " ".join(str(v) for v in node.values())
            joined_norm = normalize_time(joined)
            has_target = any(t in joined_norm for t in targets)
            availability_text = joined.lower()
            positive = any(
                token in availability_text
                for token in ["available", "space available", "reserve", "open"]
            )
            negative = any(
                token in availability_text
                for token in ["unavailable", "sold out", "full", "waitlist", "not available"]
            )
            if has_target and positive and not negative:
                for target in targets:
                    if target in joined_norm:
                        hits.append(target)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return sorted(set(hits), key=target_times.index if False else None)


def extract_availability_from_html(html: str, target_times: list[str]) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    text_blocks = []
    for row in soup.find_all(["tr", "li", "div", "section"]):
        row_text = " ".join(row.get_text(" ", strip=True).split())
        if row_text:
            text_blocks.append(row_text)
    if not text_blocks:
        text_blocks = [" ".join(soup.get_text(" ", strip=True).split())]

    hits: list[str] = []
    for target in target_times:
        target_norm = normalize_time(target)
        for block in text_blocks:
            block_norm = normalize_time(block)
            block_lower = block.lower()
            if target_norm not in block_norm:
                continue
            positive = any(
                token in block_lower
                for token in ["available", "space available", "reserve", "open"]
            )
            negative = any(
                token in block_lower
                for token in ["unavailable", "sold out", "full", "waitlist", "not available"]
            )
            if positive and not negative:
                hits.append(target)
                break
    return sorted(set(hits), key=lambda x: target_times.index(x))


def find_available_sailings(cfg: Config) -> list[str]:
    if not cfg.check_url:
        print("WSF_CHECK_URL is not set. Nothing checked.")
        return []

    body = fetch_page(cfg.check_url)
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return extract_availability_from_html(body, cfg.target_times)
    return extract_availability_from_json(data, cfg.target_times)


def load_alerted() -> set[str]:
    if not STATE_FILE.exists():
        return set()
    return set(json.loads(STATE_FILE.read_text()).get("alerted", []))


def save_alerted(alerted: set[str]) -> None:
    STATE_FILE.write_text(json.dumps({"alerted": sorted(alerted)}, indent=2))


def send_email(cfg: Config, newly_available: list[str]) -> None:
    smtp_host = os.environ["SMTP_HOST"]
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.environ["SMTP_USER"]
    smtp_password = os.environ["SMTP_PASSWORD"]
    from_email = os.getenv("FROM_EMAIL", smtp_user)

    subject = "Ferry reservation available: Port Townsend to Coupeville"
    body = f"""Good news - a WSF reservation may be available.

Route: {cfg.route}
Date: {cfg.travel_date}
Vehicle: {cfg.vehicle}
Available sailing(s): {', '.join(newly_available)}

Book here: {cfg.booking_url}

This monitor does not hold or book the reservation. Availability can disappear quickly, so open the WSF reservation page as soon as you can.
"""
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = from_email
    message["To"] = cfg.alert_email
    message.set_content(body)

    with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(message)


def main() -> int:
    cfg = load_config()
    available = find_available_sailings(cfg)
    if not available:
        print("No matching availability found.")
        return 0

    already_alerted = load_alerted()
    newly_available = [time for time in available if time not in already_alerted]
    if not newly_available:
        print("Availability found, but already alerted for those sailings.")
        return 0

    send_email(cfg, newly_available)
    save_alerted(already_alerted.union(newly_available))
    print(f"Alert sent for: {', '.join(newly_available)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
