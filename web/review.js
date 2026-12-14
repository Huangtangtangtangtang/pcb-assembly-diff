"use strict";

const byId = id => document.getElementById(id);
const APP_VERSION = "0.2.0";
let result;
let selected = "";
let reviewStates = new Map();
const labels = {
  x: "X", y: "Y", side: "板面", angle: "角度", smd: "SMD",
  part: "供应商料号", mpn: "制造商料号", footprint: "封装", value: "参数"
};
const sides = {Top: "顶面", Bottom: "底面"};
const categories = {
  "供应商料号": "料号", "制造商料号": "料号", "X (mm)": "移位", "Y (mm)": "移位",
  "角度 (°)": "旋转", "板面": "翻面", "记录": "记录增删"
};
const categoryOf = row => categories[row.field] || row.field;
const reviewKey = row => [row.ref, row.table, row.field].join("|");
const modeNames = {sample: "内置示例", files: "CSV 文件", projects: "嘉立创 EDA 工程"};

function element(tag, title, className) {
  const node = document.createElement(tag);
  if (title !== undefined) node.textContent = title;
  if (className) node.className = className;
  return node;
}

function valueText(value) {
  if (value === null) return "无记录";
  if (typeof value === "object") {
    return Object.entries(value).map(([key, item]) => (labels[key] || key) + " " + valueText(item)).join(" · ");
  }
  return sides[value] || String(value) || "空值";
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, character => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[character]);
}

function reviewFor(row) {
  const key = reviewKey(row);
  if (!reviewStates.has(key)) {
    reviewStates.set(key, {status: "pending", note: ""});
  }
  return reviewStates.get(key);
}

function choose(ref, reveal) {
  selected = ref;
  if (reveal) {
    byId("query").value = ref;
    byId("category").value = "";
  }
  const placement = result.placement.new[ref] || result.placement.old[ref];
  if (placement && byId("side").value !== "all" && byId("side").value !== placement.side) {
    byId("side").value = placement.side;
  }
  renderRows();
  drawMap();
}

function renderRows() {
  const query = byId("query").value.trim().toUpperCase();
  const category = byId("category").value;
  const rows = result.report.changes.filter(row =>
    row.ref.includes(query) && (!category || categoryOf(row) === category));
  const tbody = byId("rows");
  tbody.replaceChildren();
  byId("filtered").textContent = rows.length + " 条";
  for (const row of rows) {
    const tr = element("tr", undefined, row.ref === selected ? "selected" : "");
    const ref = element("button", row.ref);
    ref.setAttribute("aria-pressed", String(row.ref === selected));
    ref.addEventListener("click", () => {
      choose(row.ref, false);
      byId("rows").querySelector("button[aria-pressed='true']")?.focus();
    });
    const first = element("td");
    first.append(ref);
    const review = reviewFor(row);
    const status = element("select");
    status.setAttribute("aria-label", row.ref + " 复核状态");
    status.append(new Option("待确认", "pending"), new Option("已确认", "confirmed"),
      new Option("允许变更", "accepted"));
    status.value = review.status;
    status.addEventListener("change", () => {
      review.status = status.value;
      renderMetrics();
    });
    const note = element("input");
    note.value = review.note;
    note.placeholder = "填写原因";
    note.setAttribute("aria-label", row.ref + " " + row.field + " 复核备注");
    note.addEventListener("input", () => { review.note = note.value; });
    const reviewCell = element("td");
    reviewCell.append(status);
    const noteCell = element("td");
    noteCell.append(note);
    tr.append(first, element("td", row.table + " / " + row.field),
      element("td", valueText(row.before)), element("td", valueText(row.after)),
      reviewCell, noteCell);
    tbody.append(tr);
  }
  if (!rows.length) {
    const row = element("tr");
    const message = result.report.changes.length ? "没有符合筛选条件的差异" : "容差范围内未发现差异";
    const cell = element("td", message);
    cell.colSpan = 6;
    row.append(cell);
    tbody.append(row);
  }
}

function drawMap() {
  const canvas = byId("map");
  const {width, height} = canvas.getBoundingClientRect();
  if (!width || !height || !result) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  const {old, new: next} = result.placement;
  const side = byId("side").value;
  const entries = [Object.entries(old), Object.entries(next)].map(group =>
    group.filter(([, item]) => side === "all" || item.side === side));
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const [, item] of entries.flat()) {
    minX = Math.min(minX, item.x);
    minY = Math.min(minY, item.y);
    maxX = Math.max(maxX, item.x);
    maxY = Math.max(maxY, item.y);
  }
  const position = item => item ? item.x + ", " + item.y + " mm · " + sides[item.side] + " · " + item.angle + "°" : "无坐标";
  byId("position").textContent = selected
    ? selected + "｜旧版 " + position(old[selected]) + "｜新版 " + position(next[selected])
    : "选择一个位号查看前后坐标和角度。";
  ctx.font = "12px sans-serif";
  if (!Number.isFinite(minX)) {
    ctx.fillStyle = "#52647a";
    ctx.fillText("此板面没有坐标记录", 18, 28);
    return;
  }
  const scale = Math.min((width - 52) / Math.max(maxX - minX, 0.1),
    (height - 52) / Math.max(maxY - minY, 0.1));
  const point = item => [width / 2 + (item.x - (minX + (maxX - minX) / 2)) * scale,
    height / 2 - (item.y - (minY + (maxY - minY) / 2)) * scale];
  ctx.strokeStyle = "#e4eaf2";
  ctx.beginPath();
  for (let x = 20; x < width; x += 24) { ctx.moveTo(x, 0); ctx.lineTo(x, height); }
  for (let y = 20; y < height; y += 24) { ctx.moveTo(0, y); ctx.lineTo(width, y); }
  ctx.stroke();
  entries.forEach((group, version) => {
    for (const [, item] of group) {
      ctx.beginPath();
      ctx.arc(...point(item), version ? 2.4 : 4, 0, Math.PI * 2);
      ctx.fillStyle = "#087c74";
      ctx.strokeStyle = "#b34d1c";
      if (version) ctx.fill(); else ctx.stroke();
    }
  });
  const highlights = [old[selected], next[selected]].map(item =>
    item && (side === "all" || item.side === side) ? point(item) : null);
  if (highlights.every(Boolean)) {
    const [[fromX, fromY], [toX, toY]] = highlights;
    if (Math.hypot(toX - fromX, toY - fromY) > 12) {
      const heading = Math.atan2(toY - fromY, toX - fromX);
      ctx.strokeStyle = "#164fc4";
      ctx.beginPath();
      ctx.moveTo(fromX, fromY); ctx.lineTo(toX, toY);
      for (const offset of [-0.5, 0.5]) {
        ctx.moveTo(toX, toY);
        ctx.lineTo(toX - 10 * Math.cos(heading + offset), toY - 10 * Math.sin(heading + offset));
      }
      ctx.stroke();
    }
  }
  highlights.forEach((coordinates, version) => {
    if (!coordinates) return;
    ctx.beginPath();
    ctx.arc(...coordinates, version ? 6 : 10, 0, Math.PI * 2);
    ctx.lineWidth = 2;
    ctx.strokeStyle = version ? "#087c74" : "#b34d1c";
    ctx.stroke();
    if (version || !highlights[1]) {
      ctx.fillStyle = "#14243a";
      ctx.fillText(selected, Math.min(coordinates[0] + 10, width - ctx.measureText(selected).width - 3),
        coordinates[1] - 10);
    }
  });
}

function renderMetrics() {
  const {counts, changes, cross_check: checks} = result.report;
  const reviewed = changes.filter(row => reviewFor(row).status !== "pending").length;
  const metrics = [
    ["变更器件", new Set(changes.map(row => row.ref)).size],
    ["差异条数", changes.length],
    ["新增待复核", new Set(Object.values(checks.new_only).flat()).size],
    ["复核进度", reviewed + " / " + changes.length],
    ["BOM / 坐标位号（旧 → 新）", counts.old_bom + " → " + counts.new_bom + " / " +
      counts.old_pnp + " → " + counts.new_pnp]
  ];
  byId("metrics").replaceChildren(...metrics.map(([label, value]) => {
    const box = element("div");
    box.append(element("span", label), element("strong", value));
    return box;
  }));
}

function renderAudit() {
  const audit = result.audit;
  const entries = [
    ["生成时间", new Date(audit.generated_at).toLocaleString("zh-CN")],
    ["比较方式", (modeNames[audit.input_mode] || audit.input_mode) +
      (audit.mode === "selfcheck" ? " · 同版自检" : "")],
    ["工具版本", audit.app_version],
    ["比较耗时", audit.duration_seconds + " 秒"],
    ["容差", audit.settings.xy_tolerance_mm + " mm / " +
      audit.settings.angle_tolerance_degrees + "°"],
    ["EDA 桥接", audit.eda?.bridgeVersion || "不适用"],
    ["报告摘要 SHA-256", audit.report_sha256]
  ];
  for (const input of audit.inputs) {
    if (input.bom_sha256) {
      entries.push(["输入 " + input.version + " · 示例 BOM", input.bom_sha256]);
      entries.push(["输入 " + input.version + " · 示例坐标", input.pnp_sha256]);
      continue;
    }
    const identity = [input.kind, input.name, input.board].filter(Boolean).join(" · ");
    entries.push(["输入 " + input.version + (identity ? " · " + identity : ""),
      input.sha256 || input.entry_sha256 || ""]);
    if (input.tree_sha256) entries.push(["工程目录 SHA-256 · " + input.version, input.tree_sha256]);
  }
  const list = byId("audit");
  list.replaceChildren();
  for (const [label, value] of entries) {
    list.append(element("dt", label), element("dd", value));
  }
}

function showResult(source) {
  const {changes, cross_check: checks} = result.report;
  reviewStates = new Map();
  selected = changes[0]?.ref || "";
  byId("query").value = "";
  byId("side").value = "all";
  byId("category").replaceChildren(new Option("全部", ""), ...[...new Set(changes.map(categoryOf))]
    .map(item => new Option(item, item)));
  byId("reviews").replaceChildren(...[["新增待复核", "new_only"], ["旧版", "old"], ["新版", "new"]]
    .map(([title, key]) => {
      const box = element("section");
      box.append(element("h3", title));
      for (const [label, refs] of Object.entries(checks[key])) {
        const line = element("div", label + " ", "note");
        if (!refs.length) line.append("无");
        for (const ref of refs) {
          const button = element("button", ref, "ref");
          button.addEventListener("click", () => choose(ref, true));
          line.append(button);
        }
        box.append(line);
      }
      return box;
    }));
  byId("source").textContent = source + " · 单轴容差 " + result.settings.xy + " mm · 角度容差 " +
    result.settings.angle + "°";
  byId("results").hidden = false;
  renderMetrics();
  renderAudit();
  renderRows();
  drawMap();
}

function readFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("无法读取 " + file.name));
    reader.onload = () => resolve({name: file.name, data: reader.result.split(",")[1]});
    reader.readAsDataURL(file);
  });
}

async function run(mode) {
  if (!["xy", "angle"].every(id => byId(id).reportValidity())) return;
  const inputMode = mode === "selfcheck" ? byId("mode").value : mode;
  const isProject = inputMode === "projects";
  byId("run").disabled = true;
  byId("sample").disabled = true;
  byId("selfcheck").disabled = true;
  byId("results").hidden = true;
  byId("status").className = "";
  byId("status").textContent = isProject
    ? (mode === "selfcheck" ? "正在通过嘉立创 EDA CLI 两次读取同一工程…" : "正在通过嘉立创 EDA CLI 读取两版工程…")
    : (mode === "selfcheck" ? "正在执行同版自检…" : "正在比较…");
  try {
    const payload = {mode, inputMode, xy: byId("xy").value, angle: byId("angle").value};
    let source = "内置示例 · 合成数据";
    if (inputMode === "files") {
      const fileIds = mode === "selfcheck"
        ? ["old-bom", "old-pnp"] : ["old-bom", "old-pnp", "new-bom", "new-pnp"];
      const files = fileIds.map(id => byId(id).files[0]);
      if (files.some(file => !file)) throw new Error("请选择需要比较的 BOM 和贴片坐标文件");
      if (files.reduce((size, file) => size + file.size, 0) > 23 * 1024 * 1024) {
        throw new Error("四份 CSV 的总大小不能超过 23 MiB");
      }
      const loaded = await Promise.all(files.map(readFile));
      const [oldBom, oldPnp, newBom = oldBom, newPnp = oldPnp] = loaded;
      payload.old = {bom: oldBom, pnp: oldPnp};
      if (mode !== "selfcheck") payload.new = {bom: newBom, pnp: newPnp};
      source = (mode === "selfcheck" ? "同版自检 · " : "CSV · ") + files.map(file => file.name).join(" / ");
    } else if (inputMode === "projects") {
      const versions = mode === "selfcheck" ? ["old"] : ["old", "new"];
      for (const version of versions) {
        payload[version] = {path: byId(version + "-path").value.trim().replace(/^"(.*)"$/, "$1"),
          board: byId(version + "-board").value};
      }
      if (!payload.old.path) throw new Error("请粘贴旧版工程副本路径");
      const paths = mode === "selfcheck" ? [payload.old.path, payload.old.path] :
        [payload.old.path, payload.new.path];
      source = (mode === "selfcheck" ? "同版自检 · " : "嘉立创 EDA CLI · ") + paths
        .map(path => path.split(/[\\/]/).slice(-2).join("/")).join(" → ");
    } else if (mode === "selfcheck") {
      source = "同版自检 · 内置示例";
    }
    const response = await fetch("./compare", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "比较失败");
    result = data;
    showResult(source);
    byId("status").textContent = mode === "selfcheck" ? "同版自检完成" : "比较完成";
  } catch (error) {
    byId("status").className = "error";
    byId("status").textContent = "检查失败 · " + error.message;
  } finally {
    byId("run").disabled = false;
    byId("sample").disabled = false;
    byId("selfcheck").disabled = false;
  }
}

byId("mode").addEventListener("change", () => {
  for (const mode of ["files", "projects"]) {
    const active = byId("mode").value === mode;
    byId(mode).hidden = !active;
    byId(mode).querySelectorAll("fieldset").forEach(fieldset => { fieldset.disabled = !active; });
  }
  byId("input-help").textContent = byId("mode").value === "projects"
    ? "保持 EDA 专业版运行，关闭待比较的工程，在路径栏粘贴两个完整工程副本的 .eprj3 路径。"
    : "两版请使用相同的导出模板和坐标原点。";
});
byId("inputs").addEventListener("submit", event => { event.preventDefault(); run(byId("mode").value); });
byId("sample").addEventListener("click", () => run("sample"));
byId("selfcheck").addEventListener("click", () => run("selfcheck"));
byId("query").addEventListener("input", renderRows);
byId("category").addEventListener("change", renderRows);
byId("side").addEventListener("change", drawMap);
new ResizeObserver(drawMap).observe(byId("map"));
function reviewedReport() {
  return {
    report: result.report,
    audit: result.audit,
    review: result.report.changes.map(row => ({
      ref: row.ref, table: row.table, field: row.field,
      before: row.before, after: row.after, ...reviewFor(row)
    }))
  };
}

function download(content, name, type) {
  const url = URL.createObjectURL(new Blob([content], {type}));
  const link = element("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

byId("download").addEventListener("click", () => {
  download(JSON.stringify(reviewedReport(), null, 2),
    "pcb-assembly-diff-review.json", "application/json");
});
byId("download-html").addEventListener("click", () => {
  const audit = result.audit;
  const changes = result.report.changes;
  const rows = changes.map(row => {
    const review = reviewFor(row);
    return "<tr><td>" + escapeHtml(row.ref) + "</td><td>" + escapeHtml(row.table + " / " + row.field) +
      "</td><td>" + escapeHtml(valueText(row.before)) + "</td><td>" + escapeHtml(valueText(row.after)) +
      "</td><td>" + escapeHtml({pending: "待确认", confirmed: "已确认", accepted: "允许变更"}[review.status]) +
      "</td><td>" + escapeHtml(review.note) + "</td></tr>";
  }).join("");
  const auditDetails = [
    ["生成时间", new Date(audit.generated_at).toLocaleString("zh-CN")],
    ["工具版本", audit.app_version],
    ["比较方式", modeNames[audit.input_mode] + (audit.mode === "selfcheck" ? " · 同版自检" : "")],
    ["容差", audit.settings.xy_tolerance_mm + " mm / " + audit.settings.angle_tolerance_degrees + "°"],
    ["EDA 桥接", audit.eda?.bridgeVersion || "不适用"],
    ["报告摘要 SHA-256", audit.report_sha256]
  ];
  for (const input of audit.inputs) {
    const identity = [input.version, input.kind, input.name, input.board].filter(Boolean).join(" · ");
    auditDetails.push(["输入 " + identity, input.sha256 || input.entry_sha256 || input.bom_sha256 || input.pnp_sha256]);
    if (input.tree_sha256) auditDetails.push(["工程目录 " + input.version, input.tree_sha256]);
  }
  const auditRows = auditDetails.map(([key, value]) =>
    "<dt>" + escapeHtml(key) + "</dt><dd>" + escapeHtml(value) + "</dd>").join("");
  const html = "<!doctype html><html lang=\"zh-CN\"><meta charset=\"utf-8\"><title>PCB 改版贴片差异审计报告</title>" +
    "<style>body{font:14px/1.5 'Microsoft YaHei',sans-serif;color:#172536;margin:36px}h1{font-size:26px}" +
    "table{border-collapse:collapse;width:100%;margin:18px 0}th,td{border:1px solid #cbd5df;padding:7px;text-align:left}" +
    "th{background:#eef3f8}dl{display:grid;grid-template-columns:150px 1fr;gap:6px 14px}dt{color:#526579}dd{margin:0;word-break:break-all}" +
    "@media print{body{margin:0}}</style><h1>PCB 改版贴片差异审计报告</h1>" +
    "<p>#嘉立创EDA AI生态热身赛</p><dl>" + auditRows + "</dl><table><thead><tr>" +
    "<th>位号</th><th>字段</th><th>旧值</th><th>新值</th><th>复核状态</th><th>备注</th>" +
    "</tr></thead><tbody>" + rows + "</tbody></table></html>";
  download(html, "pcb-assembly-diff-audit.html", "text/html");
});
