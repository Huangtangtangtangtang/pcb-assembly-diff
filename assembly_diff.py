"""Compare PCB assembly data from two revisions of the same board."""

import argparse
import csv
import io
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path


BOM_COLUMNS = {
    "ref": ("Designator", "位号", "元件位号"),
    "part": ("Supplier Part", "LCSC Part #", "LCSC Part Number", "供应商编号", "立创编号"),
    "mpn": ("Manufacturer Part", "制造商型号", "制造商料号"),
    "footprint": ("Footprint", "封装"),
    "value": ("Value", "Comment", "参数", "名称"),
}
PNP_COLUMNS = {
    "ref": BOM_COLUMNS["ref"],
    "x": ("Mid X", "Center X", "中心X"),
    "y": ("Mid Y", "Center Y", "中心Y"),
    "side": ("Layer", "Side", "层", "所在层"),
    "angle": ("Rotation", "Angle", "旋转", "角度"),
    "smd": ("SMD", "贴片"),
}
FIELD_LABELS = {
    "part": "供应商料号", "mpn": "制造商料号", "footprint": "封装",
    "value": "参数", "x": "X (mm)", "y": "Y (mm)", "side": "板面",
    "angle": "角度 (°)", "smd": "SMD 标记",
}


def decode_table(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("gb18030")


def read_rows(content, source, aliases, required):
    lines = content.lstrip("\ufeff").splitlines()
    if not lines:
        raise ValueError(f"{source} 为空")
    delimiter = max(("\t", ",", ";"), key=lines[0].count)
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")), delimiter=delimiter, strict=True)
    headers = {header.strip().casefold(): header for header in reader.fieldnames}
    keys = {}
    for field, options in aliases.items():
        keys[field] = next((headers[name.casefold()] for name in options if name.casefold() in headers), None)
    missing = [aliases[field][0] for field in required if keys[field] is None]
    if missing:
        raise ValueError(f"{source} 缺少列 {', '.join(missing)}")
    if aliases is BOM_COLUMNS and not any(keys[field] for field in ("part", "mpn")):
        raise ValueError(f"{source} 需要供应商料号或制造商料号列")
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"{source} 第 {reader.line_num} 行列数有误")
        if any(value.strip() for value in row.values()):
            yield reader.line_num, {field: row[key].strip() for field, key in keys.items() if key is not None}


def measurements(value, *, angle=False):
    units = {"": 1, "°": 1, "deg": 1} if angle else {"": 1, "mm": 1, "mil": 0.0254}
    match = re.fullmatch(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*([a-z°]*)", value.casefold())
    if not match or match[2] not in units:
        raise ValueError(f"无效的{'角度' if angle else '坐标'} {value!r}")
    number = float(match[1]) * units[match[2]]
    if not math.isfinite(number):
        raise ValueError(f"数值超出范围 {value!r}")
    return round(number % 360 if angle else number, 9)


def parse_table(content, source, *, placement):
    aliases = PNP_COLUMNS if placement else BOM_COLUMNS
    required = ("ref", "x", "y", "side", "angle") if placement else ("ref",)
    parts = {}
    for line, row in read_rows(content, source, aliases, required):
        try:
            refs = re.split(r"[,，;；\s]+", row.pop("ref").strip())
            if not all(refs) or (placement and len(refs) != 1):
                raise ValueError("位号缺失或坐标行含多个位号")
            if placement:
                row["x"] = measurements(row["x"])
                row["y"] = measurements(row["y"])
                row["angle"] = measurements(row["angle"], angle=True)
                sides = {"t": "Top", "top": "Top", "顶层": "Top",
                         "b": "Bottom", "bottom": "Bottom", "底层": "Bottom"}
                side = sides.get(row["side"].casefold())
                if side is None:
                    raise ValueError(f"未知板面 {row['side']!r}")
                row["side"] = side
                if "smd" in row:
                    row["smd"] = row["smd"].casefold()
            for ref in refs:
                ref = ref.upper()
                if ref in parts:
                    raise ValueError(f"位号重复 {ref}")
                parts[ref] = row
        except ValueError as error:
            raise ValueError(f"{source} 第 {line} 行 {error}") from error
    if not parts:
        raise ValueError(f"{source} 没有器件记录")
    return parts


def compare(old_bom, new_bom, old_pnp, new_pnp, xy_tolerance, angle_tolerance):
    for table, old, new in (("BOM", old_bom, new_bom), ("坐标", old_pnp, new_pnp)):
        columns = next(iter(old.values())).keys() ^ next(iter(new.values())).keys()
        if columns:
            labels = ", ".join(FIELD_LABELS[field] for field in sorted(columns))
            raise ValueError(f"两版 {table} 导出列不同，请使用相同模板。差异列 {labels}")
    findings = []
    for ref in sorted(old_bom.keys() | new_bom.keys() | old_pnp.keys() | new_pnp.keys()):
        for table, old, new in (("BOM", old_bom.get(ref), new_bom.get(ref)),
                                ("坐标", old_pnp.get(ref), new_pnp.get(ref))):
            if old is None and new is None:
                continue
            if old is None or new is None:
                findings.append(dict(ref=ref, table=table, field="记录", before=old, after=new))
                continue
            for field in old.keys() & new.keys():
                before, after = old[field], new[field]
                changed = before != after
                if field in ("x", "y"):
                    changed = round(abs(after - before), 9) > xy_tolerance
                elif field == "angle":
                    changed = round(abs((after - before + 180) % 360 - 180), 9) > angle_tolerance
                if changed:
                    findings.append(dict(ref=ref, table=table, field=FIELD_LABELS[field],
                                         before=before, after=after))
    findings.sort(key=lambda item: (item["ref"], item["table"], item["field"]))
    return findings


def review_missing(bom, pnp):
    return {
        "仅在 BOM": sorted(bom.keys() - pnp.keys()),
        "仅在坐标": sorted(pnp.keys() - bom.keys()),
    }


def run_eda(cli, *args):
    result = subprocess.run([cli, *args], capture_output=True, timeout=90)
    output = result.stdout.decode("utf-8-sig", errors="replace").strip()
    try:
        envelope = json.loads(output)
    except json.JSONDecodeError as error:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"EDA CLI 未返回 JSON (退出码 {result.returncode}) {detail}") from error
    if result.returncode or not envelope.get("ok"):
        error = envelope.get("error", {})
        raise ValueError(f"EDA CLI {error.get('code', result.returncode)} {error.get('message', '')}")
    return envelope["value"]


def export_project(project, board, cli):
    if not project.is_file() or project.suffix.lower() != ".eprj3":
        raise ValueError(f"请提供存在的 .eprj3 工程入口 {project}")
    project = project.resolve()
    records = run_eda(cli, "session", "list")
    if not isinstance(records, list):
        raise ValueError("EDA CLI 返回了未知的会话列表格式")
    sessions = [entry for entry in records if entry.get("status") != "closed"]
    for entry in sessions:
        if entry.get("path") and Path(entry["path"]).resolve() == project:
            raise ValueError(f"工程已在 EDA 中打开，请先保存并关闭该工程 {project}")
    session = run_eda(cli, "open", "--path", str(project), "--headless", "true")["sessionId"]
    existing = {entry.get("sessionId") for entry in sessions}
    if session in existing:
        raise ValueError(f"EDA 复用了已有会话，已停止 {project}")
    try:
        deadline = time.monotonic() + 20
        while not run_eda(cli, "invoke", "--session", session,
                          "--code", "return await eda.dmt_Pcb.getAllPcbsInfo() ?? []"):
            if time.monotonic() >= deadline:
                raise ValueError(f"EDA 工程未加载完成或没有 PCB {project}")
            time.sleep(0.5)
        return run_eda(
            cli, "invoke", "--session", session,
            "--code-file", str(Path(__file__).with_name("export_assembly.js").resolve()),
            "--args", json.dumps({"board": board}, ensure_ascii=True),
        )
    finally:
        run_eda(cli, "session", "close", "--session", session, "--destroy")


def nonnegative(text):
    value = float(text)
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError("请输入有限的非负数")
    return value


def build_report(old, new, xy_tolerance, angle_tolerance):
    old_bom, old_pnp = old
    new_bom, new_pnp = new
    findings = compare(old_bom, new_bom, old_pnp, new_pnp, xy_tolerance, angle_tolerance)
    old_missing, new_missing = review_missing(*old), review_missing(*new)
    return {
        "counts": {"old_bom": len(old_bom), "new_bom": len(new_bom),
                   "old_pnp": len(old_pnp), "new_pnp": len(new_pnp)},
        "changes": findings,
        "cross_check": {"old": old_missing, "new": new_missing, "new_only": {
            key: sorted(set(new_missing[key]) - set(old_missing[key])) for key in new_missing
        }},
    }


def project_revision(project, board, cli):
    exports = export_project(project, board, cli)
    return tuple(parse_table(exports[kind], f"{project.name} / {kind}", placement=kind == "pnp")
                 for kind in ("bom", "pnp"))


def main(argv=None):
    parser = argparse.ArgumentParser(description="比较嘉立创 EDA 两版 PCB 的贴片交付资料")
    modes = parser.add_subparsers(dest="mode", required=True)
    files = modes.add_parser("files", help="比较已导出的 BOM 和贴片坐标 CSV")
    for option in ("old-bom", "old-pnp", "new-bom", "new-pnp"):
        files.add_argument(f"--{option}", type=Path, required=True)
    projects = modes.add_parser("projects", help="通过嘉立创 EDA CLI 从本地工程导出并比较")
    projects.add_argument("old", type=Path)
    projects.add_argument("new", type=Path)
    projects.add_argument("--old-board", help="旧版 PCB 名称或 UUID")
    projects.add_argument("--new-board", help="新版 PCB 名称或 UUID")
    projects.add_argument("--cli", default="lceda-pro", help="嘉立创 EDA CLI 位置")
    for mode in (files, projects):
        mode.add_argument("--xy-tolerance", type=nonnegative, default=0.05, help="单轴容差，默认 0.05 mm")
        mode.add_argument("--angle-tolerance", type=nonnegative, default=1, help="角度容差，默认 1°")
        mode.add_argument("--json", action="store_true", help="输出 JSON，便于 CI 使用")
    args = parser.parse_args(argv)

    try:
        revisions = []
        for version in ("old", "new"):
            if args.mode == "projects":
                project = getattr(args, version)
                revisions.append(project_revision(project, getattr(args, f"{version}_board"), args.cli))
            else:
                paths = [getattr(args, f"{version}_{kind}") for kind in ("bom", "pnp")]
                revisions.append(tuple(parse_table(decode_table(path.read_bytes()), path, placement=index == 1)
                                       for index, path in enumerate(paths)))
        report = build_report(*revisions, args.xy_tolerance, args.angle_tolerance)
    except (OSError, ValueError, csv.Error, subprocess.TimeoutExpired) as error:
        print(f"检查失败 {error}", file=sys.stderr)
        return 2

    findings = report["changes"]
    old_missing, new_missing, added_review = (
        report["cross_check"][key] for key in ("old", "new", "new_only")
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        counts = report["counts"]
        print(f"BOM {counts['old_bom']} → {counts['new_bom']}，坐标 {counts['old_pnp']} → {counts['new_pnp']}")
        print(f"差异 {len(findings)} 条")
        for item in findings:
            before, after = item["before"], item["after"]
            if item["field"] == "记录":
                detail = "新增" if before is None else "移除"
            else:
                detail = f"{item['field']} {before!s} → {after!s}"
            print(f"{item['ref']} [{item['table']}] {detail}")
        for title, group in (("旧版", old_missing), ("新版", new_missing), ("新增待复核", added_review)):
            for label, refs in group.items():
                if refs:
                    print(f"{title} {label} {', '.join(refs)}")
    return int(bool(findings or any(added_review.values())))


if __name__ == "__main__":
    sys.exit(main())
