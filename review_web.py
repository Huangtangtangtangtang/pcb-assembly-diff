"""Serve the PCB revision review interface on the local loopback address."""

import argparse
import base64
import csv
from datetime import datetime, timezone
from functools import partial
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import subprocess
import time
import webbrowser

from assembly_diff import build_report, decode_table, nonnegative, parse_table, project_revision, run_eda
from examples.check_examples import BOM, CHANGED_BOM, PNP


ASSETS = Path(__file__).with_name("web")
APP_VERSION = "0.2.0"
FILES = {"": ("index.html", "text/html"), "review.css": ("review.css", "text/css"),
         "review.js": ("review.js", "application/javascript")}


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def project_manifest(project):
    root = project.parent
    tree_digest = hashlib.sha256()
    file_count = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        relative = path.relative_to(root).as_posix()
        relative_bytes = relative.encode("utf-8")
        data = path.read_bytes()
        tree_digest.update(len(relative_bytes).to_bytes(8, "big"))
        tree_digest.update(relative_bytes)
        tree_digest.update(len(data).to_bytes(8, "big"))
        tree_digest.update(data)
        file_count += 1
    return {
        "name": project.name,
        "entry_sha256": sha256_bytes(project.read_bytes()),
        "tree_sha256": tree_digest.hexdigest(),
        "file_count": file_count,
    }


def parse_file_tables(fields, version):
    tables = []
    manifest = []
    for kind in ("bom", "pnp"):
        file_data = fields[kind]
        data = base64.b64decode(file_data["data"], validate=True)
        label = "旧版" if version == "old" else "新版"
        tables.append(parse_table(decode_table(data), f"{label} {file_data['name']}",
                                  placement=kind == "pnp"))
        manifest.append({
            "version": version,
            "kind": kind,
            "name": file_data["name"],
            "size": len(data),
            "sha256": sha256_bytes(data),
        })
    return tables, manifest


def compare_request(payload, cli):
    started = time.monotonic()
    mode = payload["mode"]
    input_mode = payload.get("inputMode", mode)
    xy = nonnegative(str(payload["xy"]))
    angle = nonnegative(str(payload["angle"]))
    audit_inputs = []
    eda = None
    if input_mode == "sample":
        sources = ((BOM, PNP), (CHANGED_BOM, PNP.split("R2\t")[0].replace(
            "10mm\t20mm\tT\t359.5", "10.2mm\t20mm\tB\t90")))
        if mode == "selfcheck":
            sources = (sources[0], sources[0])
        revisions = [
            (parse_table(bom, "示例 BOM", placement=False),
             parse_table(pnp, "示例坐标", placement=True))
            for bom, pnp in sources
        ]
        audit_inputs = [{
            "version": version,
            "bom_sha256": sha256_bytes(bom.encode("utf-8")),
            "pnp_sha256": sha256_bytes(pnp.encode("utf-8")),
        } for version, (bom, pnp) in zip(("old", "new"), sources)]
    elif input_mode == "files":
        revisions = []
        sources = (("old", payload["old"]), ("new", payload["new"])) if mode != "selfcheck" else (
            ("old", payload["old"]), ("new", payload["old"]))
        for version, fields in sources:
            tables, manifest = parse_file_tables(fields, version)
            revisions.append(tables)
            audit_inputs.extend(manifest)
    elif input_mode == "projects":
        revisions = []
        eda = run_eda(cli, "doctor")
        sources = (("old", payload["old"]), ("new", payload["new"])) if mode != "selfcheck" else (
            ("old", payload["old"]), ("new", payload["old"]))
        for version, fields in sources:
            project = Path(fields["path"].strip())
            if not project.is_absolute():
                raise ValueError("请粘贴 .eprj3 工程副本的绝对路径")
            board = fields["board"].strip() or None
            revisions.append(project_revision(project, board, cli))
            audit_inputs.append({"version": version, "board": board, **project_manifest(project)})
    else:
        raise ValueError("未知输入方式")
    report = build_report(*revisions, xy, angle)
    report_digest = sha256_bytes(json.dumps(
        report, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8"))
    audit = {
        "schema": "pcb-assembly-diff/1",
        "app_version": APP_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "input_mode": input_mode,
        "duration_seconds": round(time.monotonic() - started, 3),
        "settings": {"xy_tolerance_mm": xy, "angle_tolerance_degrees": angle},
        "eda": eda,
        "inputs": audit_inputs,
        "report_sha256": report_digest,
    }
    return {"report": report, "placement": {"old": revisions[0][1], "new": revisions[1][1]},
            "settings": {"xy": xy, "angle": angle}, "audit": audit}


class ReviewHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, origin, token, cli, **kwargs):
        self.origin = origin
        self.token = token
        self.cli = cli
        super().__init__(*args, **kwargs)

    def respond(self, status, content, mime):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        prefix = f"/{self.token}/"
        asset = FILES.get(self.path[len(prefix):]) if self.path.startswith(prefix) else None
        if self.headers.get("Host") != self.origin.removeprefix("http://") or not asset:
            self.send_error(404)
            return
        name, mime = asset
        self.respond(200, (ASSETS / name).read_bytes(), mime)

    def do_POST(self):
        if (self.path != f"/{self.token}/compare"
                or self.headers.get("Host") != self.origin.removeprefix("http://")
                or self.headers.get("Origin") != self.origin):
            self.send_error(403)
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 32 * 1024 * 1024:
                raise ValueError("请求为空或文件总大小超出限制")
            payload = json.loads(self.rfile.read(size))
            result = compare_request(payload, self.cli)
            response = 200
        except (OSError, ValueError, TypeError, KeyError, AttributeError, csv.Error,
                argparse.ArgumentTypeError, subprocess.TimeoutExpired) as error:
            result = {"error": str(error)}
            response = 400
        self.respond(response, json.dumps(result, ensure_ascii=False).encode("utf-8"), "application/json")

    def log_message(self, *_):
        pass


def main():
    parser = argparse.ArgumentParser(description="启动 PCB 改版贴片差异检查网页")
    parser.add_argument("--cli", default="lceda-pro", help="嘉立创 EDA CLI 可执行文件")
    parser.add_argument("--no-browser", action="store_true", help="只显示访问地址")
    args = parser.parse_args()
    with HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler) as server:
        origin = f"http://127.0.0.1:{server.server_port}"
        token = secrets.token_urlsafe(18)
        server.RequestHandlerClass = partial(ReviewHandler, origin=origin, token=token, cli=args.cli)
        url = f"{origin}/{token}/"
        print(url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
