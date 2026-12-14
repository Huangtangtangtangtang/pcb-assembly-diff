"""Verify the local review service and its deterministic sample reports."""

import base64
import json
from pathlib import Path
import subprocess
import sys
from urllib.request import Request, urlopen

from check_examples import BOM, CHANGED_BOM, PNP


ROOT = Path(__file__).resolve().parents[1]


def encoded_file(contents):
    return {"name": "input.csv", "data": base64.b64encode(contents.encode("utf-16")).decode("ascii")}


if __name__ == "__main__":
    process = subprocess.Popen(
        [sys.executable, "-u", str(ROOT / "review_web.py"), "--no-browser"],
        cwd=ROOT, stdout=subprocess.PIPE, text=True,
    )
    try:
        url = process.stdout.readline().strip()
        if not url.startswith("http://127.0.0.1:"):
            raise RuntimeError("网页服务没有返回本机地址")
        origin = url[:url.index("/", 7)]
        with urlopen(url, timeout=5) as response:
            assert response.status == 200 and b"PCB" in response.read()

        def compare(payload):
            request = Request(
                url + "compare", json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "Origin": origin},
            )
            with urlopen(request, timeout=120) as response:
                return json.load(response)

        settings = {"xy": 0.05, "angle": 1}
        sample = compare({"mode": "sample", "inputMode": "sample", **settings})
        assert len(sample["report"]["changes"]) == 5
        assert sample["report"]["cross_check"]["new_only"]["仅在 BOM"] == ["R2"]
        assert sample["audit"]["schema"] == "pcb-assembly-diff/1"
        print("通过 1/3 · 工作台内置示例、交叉复核与审计记录")

        selfcheck = compare({"mode": "selfcheck", "inputMode": "sample", **settings})
        assert not selfcheck["report"]["changes"]
        assert selfcheck["audit"]["mode"] == "selfcheck"
        print("通过 2/3 · 同版自检为零差异")

        files = compare({
            "mode": "files", "inputMode": "files", **settings,
            "old": {"bom": encoded_file(BOM), "pnp": encoded_file(PNP)},
            "new": {"bom": encoded_file(CHANGED_BOM), "pnp": encoded_file(PNP)},
        })
        changes = files["report"]["changes"]
        assert len(changes) == 1 and changes[0]["ref"] == "R1"
        assert files["audit"]["inputs"][0]["sha256"]
        print("通过 3/3 · CSV 上传、比较结果与输入哈希")
    finally:
        process.terminate()
