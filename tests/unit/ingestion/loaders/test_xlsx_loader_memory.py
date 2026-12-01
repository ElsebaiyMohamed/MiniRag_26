import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("resource", reason="RSS measurement requires resource.getrusage")
pytest.importorskip("openpyxl", reason="XLSX tests require the optional 'xlsx' extra")

from openpyxl import Workbook

MAX_PEAK_RSS_MB = 256


@pytest.mark.skipif(
    os.getenv("RUN_XLSX_MEMORY_TEST") != "1",
    reason="Set RUN_XLSX_MEMORY_TEST=1 to run the 50k-row RSS benchmark",
)
def test_50k_row_workbook_stays_within_memory_budget(tmp_path: Path):
    path = tmp_path / "50k_rows.xlsx"
    workbook = Workbook(write_only=True)
    worksheet = workbook.create_sheet("Measurements")
    worksheet.append(["id", "name", "value", "active"])
    for row_number in range(1, 50_001):
        worksheet.append(
            [row_number, f"record-{row_number}", row_number / 10, True]
        )
    workbook.save(path)
    workbook.close()

    script = (
        "import resource, sys; "
        "from pathlib import Path; "
        "from ingestion.loaders.xlsx import XlsxLoader; "
        "documents = XlsxLoader(rows_per_doc=100).load(Path(sys.argv[1])); "
        "assert len(documents) == 500; "
        "print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)"
    )
    completed = subprocess.run(
        [sys.executable, "-c", script, str(path)],
        check=True,
        capture_output=True,
        text=True,
        env={
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.environ.get("HOME", str(tmp_path)),
            "PYTHONNOUSERSITE": "1",
            "PYTHONPATH": str(Path(__file__).resolve().parents[4] / "src"),
        },
    )

    peak_rss = int(completed.stdout.strip().splitlines()[-1])
    # ru_maxrss is KiB on Linux and bytes on macOS.
    peak_rss_mb = peak_rss / (1024 if sys.platform != "darwin" else 1024**2)

    assert peak_rss_mb < MAX_PEAK_RSS_MB, (
        f"50k-row XLSX load peaked at {peak_rss_mb:.1f} MB RSS; "
        f"budget is {MAX_PEAK_RSS_MB} MB"
    )
