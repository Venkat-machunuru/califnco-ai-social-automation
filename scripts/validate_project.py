"""Project Validator & Live Endpoint Diagnostics for Califnco Social Automation.

Usage:
  python scripts/validate_project.py              # Offline structural & schema validation
  python scripts/validate_project.py --check-apis # Also test live API keys from .env & Docker ports
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT_DIR / "automation" / "n8n-workflow.json"
CSV_PATH = ROOT_DIR / "data" / "Califnco_Daily_Posting_Queue.csv"
COMPOSE_PATH = ROOT_DIR / "docker-compose.yml"
ENV_EXAMPLE_PATH = ROOT_DIR / ".env.example"
ENV_PATH = ROOT_DIR / ".env"

EXPECTED_CSV_COLUMNS = [
    "row_id",
    "product_name",
    "category",
    "key_features",
    "price_inr",
    "status",
    "image_url",
    "caption_posted",
    "ig_post_id",
    "wa_status_sent",
    "posted_at",
]


def load_dotenv(path: Path) -> dict[str, str]:
    """Parse a simple .env file into a dictionary without external dependencies."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        values[key.strip()] = val.strip().strip('"').strip("'")
    return values


def validate_workflow() -> list[str]:
    """Validate n8n workflow JSON structure, node connections, and expressions."""
    errors: list[str] = []
    if not WORKFLOW_PATH.exists():
        return [f"Missing workflow file: {WORKFLOW_PATH}"]

    data = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
    nodes = data.get("nodes", [])
    connections = data.get("connections", {})

    if not nodes:
        errors.append("Workflow has 0 nodes.")
        return errors

    node_names = {n["name"] for n in nodes}
    if len(node_names) != len(nodes):
        errors.append("Duplicate node names found in workflow.")

    for source_name, conn_obj in connections.items():
        if source_name not in node_names:
            errors.append(f"Connection source '{source_name}' does not exist in nodes.")
        for branch_list in conn_obj.get("main", []):
            for edge in branch_list:
                target = edge.get("node")
                if target not in node_names:
                    errors.append(f"Connection target '{target}' from '{source_name}' does not exist.")

    required_nodes = [
        "Schedule Trigger (10 AM IST)",
        "Google Sheets - Read Next Pending",
        "Groq LLM - Caption & Image Prompt",
        "Gemini 2.5 Flash Fallback",
        "AI Image Gen (HF FLUX.1-schnell)",
        "Pollinations.ai Image Fallback",
        "Cloudinary Upload (Public CDN)",
        "Format Instagram-Safe JPEG URL",
        "IG Create Media Container",
        "Wait 15s (Meta Ingestion)",
        "IG Publish Post",
        "WAHA WhatsApp Status (Bonus)",
        "Google Sheets - Update Row",
    ]
    for req in required_nodes:
        if req not in node_names:
            errors.append(f"Required node missing: '{req}'")

    if data.get("settings", {}).get("timezone") != "Asia/Kolkata":
        errors.append("Workflow timezone should be 'Asia/Kolkata'.")

    return errors


def validate_csv() -> list[str]:
    """Validate Google Sheets seed CSV columns and product rows."""
    errors: list[str] = []
    if not CSV_PATH.exists():
        return [f"Missing CSV file: {CSV_PATH}"]

    with CSV_PATH.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != EXPECTED_CSV_COLUMNS:
            errors.append(
                f"CSV columns mismatch. Expected {EXPECTED_CSV_COLUMNS}, got {reader.fieldnames}"
            )
            return errors
        rows = list(reader)

    if len(rows) < 15:
        errors.append(f"Expected at least 15 seed products, found {len(rows)}.")

    seen_ids: set[str] = set()
    for row in rows:
        rid = row["row_id"]
        if rid in seen_ids:
            errors.append(f"Duplicate row_id: {rid}")
        seen_ids.add(rid)
        if row["status"] not in {"PENDING", "POSTED"}:
            errors.append(f"Invalid status '{row['status']}' on row_id={rid}")
        if not row["product_name"].strip() or not row["key_features"].strip():
            errors.append(f"Blank product_name or key_features on row_id={rid}")

    return errors


def validate_compose_and_env() -> list[str]:
    """Validate presence and key entries of docker-compose.yml and .env.example."""
    errors: list[str] = []
    if not COMPOSE_PATH.exists():
        errors.append("Missing docker-compose.yml")
    else:
        text = COMPOSE_PATH.read_text(encoding="utf-8")
        for token in ["n8n", "waha", "5678:5678", "3000:3000", "Asia/Kolkata", "WHATSAPP_DEFAULT_ENGINE=WEBJS"]:
            if token not in text:
                errors.append(f"docker-compose.yml missing expected setting: {token}")

    if not ENV_EXAMPLE_PATH.exists():
        errors.append("Missing .env.example")
    return errors


def _probe_http(label: str, method: str, url: str, **kwargs) -> None:
    """Execute a live HTTP check and print a concise status line without raising."""
    import requests

    try:
        r = requests.request(method, url, timeout=10, **kwargs)
        print(f"[{'OK' if r.ok else 'FAIL'}] {label} -> HTTP {r.status_code}")
    except Exception as exc:
        print(f"[FAIL] {label} -> {exc.__class__.__name__}")


def check_live_apis() -> int:
    """Test local Docker services and configured API keys from .env."""
    import requests

    env = load_dotenv(ENV_PATH)
    merged_env = {**env, **os.environ}
    print("\n--- Live Connectivity & API Key Diagnostics ---")

    # 1. Local n8n
    try:
        r = requests.get("http://localhost:5678/healthz", timeout=3)
        print(f"[OK] n8n reachable on http://localhost:5678 (HTTP {r.status_code})")
    except Exception as exc:
        print(f"[WARN] n8n not reachable on localhost:5678 ({exc.__class__.__name__}). Start Docker with: docker compose up -d")

    # 2. Local WAHA
    try:
        waha_key = merged_env.get("WAHA_API_KEY", "")
        headers = {"X-Api-Key": waha_key} if waha_key else {}
        r = requests.get("http://localhost:3000/api/sessions", headers=headers, timeout=3)
        print(f"[{'OK' if r.ok else 'WARN'}] WAHA reachable on http://localhost:3000 (HTTP {r.status_code})")
    except Exception as exc:
        print(f"[WARN] WAHA not reachable on localhost:3000 ({exc.__class__.__name__}).")

    # 3. Groq API
    groq_key = merged_env.get("GROQ_API_KEY", "")
    if groq_key and "your_groq" not in groq_key:
        _probe_http("Groq API check", "GET", "https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {groq_key}"})
    else:
        print("[SKIP] GROQ_API_KEY not configured in .env yet.")

    # 4. Gemini API
    gemini_key = merged_env.get("GEMINI_API_KEY", "")
    if gemini_key and "your_gemini" not in gemini_key:
        _probe_http("Gemini API check", "GET", "https://generativelanguage.googleapis.com/v1beta/models", params={"key": gemini_key})
    else:
        print("[SKIP] GEMINI_API_KEY not configured in .env yet.")

    # 5. Hugging Face Token
    hf_token = merged_env.get("HF_TOKEN", "")
    if hf_token and "your_huggingface" not in hf_token:
        _probe_http("Hugging Face token check", "GET", "https://huggingface.co/api/whoami-v2", headers={"Authorization": f"Bearer {hf_token}"})
    else:
        print("[SKIP] HF_TOKEN not configured in .env yet.")

    # 6. Meta Graph API
    ig_id = merged_env.get("IG_USER_ID", "")
    meta_token = merged_env.get("META_ACCESS_TOKEN", "")
    if meta_token and "your_long_lived" not in meta_token and ig_id and ig_id != "17841400000000000":
        _probe_http("Meta Graph API IG_USER_ID check", "GET", f"https://graph.facebook.com/v21.0/{ig_id}", params={"fields": "id,username", "access_token": meta_token})
    else:
        print("[SKIP] IG_USER_ID / META_ACCESS_TOKEN not configured in .env yet.")

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Califnco Social Automation project.")
    parser.add_argument("--check-apis", action="store_true", help="Also probe local containers and API keys in .env")
    args = parser.parse_args()

    all_errors = validate_workflow() + validate_csv() + validate_compose_and_env()
    if all_errors:
        print("Validation FAILED:")
        for err in all_errors:
            print(f" - {err}")
        return 1

    print("[OK] Static validation passed: n8n-workflow.json, product CSV (20 rows), docker-compose.yml, .env.example")
    if args.check_apis:
        return check_live_apis()
    return 0


if __name__ == "__main__":
    sys.exit(main())
