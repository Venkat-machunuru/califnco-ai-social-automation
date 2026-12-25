"""Automated tests for Califnco Social Automation.

Validates:
1. Project files, CSV schema, Docker Compose settings, and n8n DAG wiring.
2. Actual JavaScript execution of every n8n Code node via Node.js against realistic
   Groq, Gemini, Markdown-fenced, Cloudinary WebP, and WAHA success/failure payloads.
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

from scripts.validate_project import (
    WORKFLOW_PATH,
    validate_compose_and_env,
    validate_csv,
    validate_workflow,
)


def run_n8n_code_node(node_name: str, input_json: dict, node_outputs: dict[str, dict]) -> dict:
    """Execute the exact jsCode from a workflow Code node using Node.js."""
    workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
    target_node = next(n for n in workflow["nodes"] if n["name"] == node_name)
    js_code = target_node["parameters"]["jsCode"]

    harness = f"""
const nodeOutputs = {json.dumps(node_outputs)};
const $input = {{
  first: () => ({{ json: {json.dumps(input_json)} }})
}};
const $ = (name) => ({{
  first: () => ({{ json: nodeOutputs[name] }})
}});
function runNode() {{
{js_code}
}}
const out = runNode();
console.log(JSON.stringify(out));
"""
    proc = subprocess.run(
        ["node", "-e", harness],
        capture_output=True,
        text=True,
        check=True,
    )
    parsed = json.loads(proc.stdout.strip())
    return parsed[0]["json"]


class TestProjectStructure(unittest.TestCase):
    def test_static_project_validation(self) -> None:
        self.assertEqual(validate_workflow(), [])
        self.assertEqual(validate_csv(), [])
        self.assertEqual(validate_compose_and_env(), [])


class TestN8nCodeNodes(unittest.TestCase):
    PRODUCT_ROW = {
        "row_id": "1",
        "product_name": "AquaPure Copper+ RO+UV 12L Purifier",
        "category": "Water Purifier",
        "key_features": "7-Stage RO+UV+Copper, 12L Tank, Mineral Guard, Smart TDS Display",
        "price_inr": "₹11999",
    }

    def test_parse_groq_json_with_markdown_fence(self) -> None:
        groq_payload = {
            "choices": [
                {
                    "message": {
                        "content": '```json\n{"image_prompt":"Studio shot of purifier","caption":"Pure water daily!","hashtags":"#WaterPurifier #Califnco"}\n```'
                    }
                }
            ]
        }
        out = run_n8n_code_node(
            "Parse & Validate AI JSON",
            groq_payload,
            {"Google Sheets - Read Next Pending": self.PRODUCT_ROW},
        )
        self.assertEqual(out["row_id"], "1")
        self.assertEqual(out["image_prompt"], "Studio shot of purifier")
        self.assertEqual(out["encoded_prompt"], "Studio%20shot%20of%20purifier")
        self.assertIn("#WaterPurifier", out["full_caption"])

    def test_parse_gemini_fallback_json(self) -> None:
        gemini_payload = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {
                                        "image_prompt": "Minimalist Indian kitchen purifier",
                                        "caption": "Upgrade your hydration.",
                                        "hashtags": "#PureWater #ROPurifier",
                                    }
                                )
                            }
                        ]
                    }
                }
            ]
        }
        out = run_n8n_code_node(
            "Parse & Validate AI JSON",
            gemini_payload,
            {"Google Sheets - Read Next Pending": self.PRODUCT_ROW},
        )
        self.assertEqual(out["product_name"], self.PRODUCT_ROW["product_name"])
        self.assertEqual(out["caption"], "Upgrade your hydration.")

    def test_cloudinary_jpeg_transformation_prevents_webp_error(self) -> None:
        cloud_resp = {
            "secure_url": "https://res.cloudinary.com/demo/image/upload/v1734500000/purifier.webp"
        }
        ai_data = {
            "row_id": "1",
            "product_name": self.PRODUCT_ROW["product_name"],
            "price_inr": self.PRODUCT_ROW["price_inr"],
            "full_caption": "Caption\n\n#WaterPurifier",
        }
        out = run_n8n_code_node(
            "Format Instagram-Safe JPEG URL",
            cloud_resp,
            {"Parse & Validate AI JSON": ai_data},
        )
        self.assertEqual(
            out["ig_safe_image_url"],
            "https://res.cloudinary.com/demo/image/upload/f_jpg,q_90,w_1080,h_1080,c_fill/v1734500000/purifier.webp",
        )

    def test_prepare_sheet_audit_payload_handles_waha_failure_gracefully(self) -> None:
        meta_data = {
            "row_id": "1",
            "ig_safe_image_url": "https://res.cloudinary.com/demo/image/upload/f_jpg,q_90,w_1080,h_1080,c_fill/v1/p.jpg",
            "full_caption": "Hello\n\n#Tag",
        }
        ig_resp = {"id": "18042918273645120"}
        waha_err = {"error": {"message": "Connection refused http://waha:3000"}}
        out = run_n8n_code_node(
            "Prepare Sheet Audit Payload",
            {},
            {
                "Format Instagram-Safe JPEG URL": meta_data,
                "IG Publish Post": ig_resp,
                "WAHA WhatsApp Status (Bonus)": waha_err,
            },
        )
        self.assertEqual(out["status"], "POSTED")
        self.assertEqual(out["ig_post_id"], "18042918273645120")
        self.assertEqual(out["wa_status_sent"], "SKIPPED")
        self.assertTrue(out["posted_at"].endswith("IST"))

    def test_prepare_sheet_audit_payload_records_waha_success(self) -> None:
        meta_data = {
            "row_id": "2",
            "ig_safe_image_url": "https://res.cloudinary.com/demo/image/upload/f_jpg,q_90,w_1080,h_1080,c_fill/v1/p2.jpg",
            "full_caption": "Hello2\n\n#Tag",
        }
        ig_resp = {"id": "18042918273645999"}
        waha_ok = {"id": "true_status@broadcast_3EB0"}
        out = run_n8n_code_node(
            "Prepare Sheet Audit Payload",
            {},
            {
                "Format Instagram-Safe JPEG URL": meta_data,
                "IG Publish Post": ig_resp,
                "WAHA WhatsApp Status (Bonus)": waha_ok,
            },
        )
        self.assertEqual(out["wa_status_sent"], "YES")


if __name__ == "__main__":
    unittest.main()
