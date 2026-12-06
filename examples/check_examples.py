"""Run three reproducible black-box cases using synthetic exports."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


SCRIPT = Path(__file__).resolve().parents[1] / "assembly_diff.py"
BOM = "Designator\tSupplier Part\tFootprint\nR1,R2\tC25804\tR0603\n"
PNP = "Designator\tMid X\tMid Y\tLayer\tRotation\tSMD\nR1\t10mm\t20mm\tT\t359.5\tYes\nR2\t12mm\t20mm\tT\t0\tYes\n"
CHANGED_BOM = "Designator\tSupplier Part\tFootprint\nR1\tC25803\tR0603\nR2\tC25804\tR0603\n"


def run_case(new_bom, new_pnp):
    with TemporaryDirectory() as directory:
        command = [sys.executable, "-X", "utf8", str(SCRIPT), "files", "--json"]
        for flag, contents in (("old-bom", BOM), ("old-pnp", PNP),
                               ("new-bom", new_bom), ("new-pnp", new_pnp)):
            path = Path(directory) / f"{flag}.csv"
            path.write_text(contents, encoding="utf-16")
            command.extend((f"--{flag}", str(path)))
        result = subprocess.run(command, encoding="utf-8", capture_output=True)
        if not result.stdout:
            raise RuntimeError(f"工具运行失败 ({result.returncode}) {result.stderr}")
        return result.returncode, json.loads(result.stdout)


def verify(exit_code, report, expected_exit, expected_changes, expected_missing):
    actual = {
        (item["ref"], item["table"], item["field"]) for item in report["changes"]
    }
    assert exit_code == expected_exit, (exit_code, expected_exit)
    assert actual == expected_changes, (actual, expected_changes)
    assert report["cross_check"]["new_only"]["仅在 BOM"] == expected_missing, report


if __name__ == "__main__":
    code, report = run_case(BOM, PNP.replace("359.5", "0"))
    verify(code, report, 0, set(), [])
    print("通过 1/3 · 同版、角度跨 0° 且在容差内")

    code, report = run_case(CHANGED_BOM, PNP.replace("10mm\t20mm\tT\t359.5", "10.2mm\t20mm\tB\t90"))
    expected = {("R1", "BOM", "供应商料号"), ("R1", "坐标", "X (mm)"),
                ("R1", "坐标", "角度 (°)"), ("R1", "坐标", "板面")}
    verify(code, report, 1, expected, [])
    print("通过 2/3 · R1 换料、平移、翻面并旋转")

    code, report = run_case(BOM, PNP.split("R2\t")[0])
    verify(code, report, 1, {("R2", "坐标", "记录")}, ["R2"])
    print("通过 3/3 · R2 坐标被移除，新增待复核")
