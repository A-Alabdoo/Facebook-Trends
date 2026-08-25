"""Export the final cleaned trend dataset and summary as JSON."""

import json
from datetime import datetime
from pathlib import Path

from config import FINAL_OUTPUT_FILE


def export_report(posts: list, summary: dict, output_path: str = FINAL_OUTPUT_FILE) -> str:
    """Write the final report in a structured JSON format."""
    report = {
        "generated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": summary,
        "posts": posts,
    }

    try:
        with open(output_path, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
        return output_path
    except OSError as exc:
        raise RuntimeError(f"فشل حفظ ملف التقرير النهائي: {exc}") from exc
