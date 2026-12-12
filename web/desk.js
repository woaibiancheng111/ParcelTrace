"use strict";
const $ = (s) => document.querySelector(s),
  esc = (x) =>
    String(x ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
const statuses = {
    new: "待调查",
    pending: "待审批",
    closed: "已归档",
    approved: "已建单",
    rejected: "已驳回",
  },
  kinds = {
    packed: "打包完成",
    handover: "仓库交接",
    accepted: "承运揽收",
    hub: "分拨扫描",
    delivered: "签收",
    exception: "异常上报",
  };
const explain = {
  delivered: "已有明确的签收扫描，调查到此结束。",
  exception: "承运方最后一条轨迹为异常上报，未见后续恢复记录。",
  pickup_gap: "交接已满 4 小时，承运记录已同步至快照时刻，仍无揽收。",
  warehouse_late: "已到交接截止时间，两个来源均完整，未发现仓库交接。",
  stalled: "承运记录完整，最近一次轨迹距快照时刻已满 24 小时。",
  unknown: "数据水位落后于快照时刻。暂不能把缺失的扫描判定为履约异常。",
  on_track: "现有证据未触发超时或异常规则。",
};
const tz = (x) =>
  new Date(x).toLocaleString("zh-CN", {
    timeZone: "Asia/Shanghai",
    hour12: false,
  });
let rows = [],
  id = null,
  seq = 0,
  timer;
function notice(m) {
  $("#notice").textContent = m;
  clearTimeout(timer);
  timer = setTimeout(() => ($("#notice").textContent = ""), 5000);
}
async function api(path, method = "GET", data) {
  const r = await fetch(path, {
    method,
    headers: data ? { "Content-Type": "application/json" } : {},
    body: data ? JSON.stringify(data) : undefined,
  });
  const j = await r.json();
  if (!r.ok)
    throw Error(
      typeof j.detail === "string"
        ? j.detail
        : j.detail?.[0]?.msg || "请求失败",
    );
  return j;
}
function list() {
  let q = $("#search").value.toLowerCase(),
    items = rows.filter((x) => (x.route + x.id).toLowerCase().includes(q));
  $("#list").innerHTML =
    items
      .map(
        (x) =>
          `<button data-id="${esc(x.id)}" class="${x.id === id ? "sel" : ""}"><div class="line"><b>${esc(x.id)}</b><span class="pill ${x.status}">${statuses[x.status]}</span></div><small>${esc(x.route)}</small></button>`,
      )
      .join("") || "<p>没有匹配的运单。</p>";
}
async function choose(next) {
  id = next;
  const ticket = ++seq;
  list();
  $("#detail").textContent = "正在读取快照…";
  let d = await api("/api/cases/" + next);
  if (ticket === seq) render(d);
}
async function refresh(next) {
  rows = await api("/api/cases");
  if (next || id || rows.length) await choose(next || id || rows[0].id);
  else list();
}
function render(d) {
  const m = d.manifest,
    r = d.report;
  $("#detail").innerHTML =
    `<div class="ticket" id="manifest:${esc(id)}"><div class="line"><strong>运单 / ${esc(id)}</strong><span class="barcode" aria-hidden="true"></span></div><h1>${esc(m.route)}</h1><span class="pill ${d.status}">${statuses[d.status]}</span><div class="ticketfoot"><span>快照　${tz(m.as_of)}</span><span>交接截止　${tz(m.due)}</span><span>北京时间</span></div></div>
<section><div class="line"><h2>${r ? esc(r.label) : "调查该运单"}</h2>${r ? "" : '<button class="action" id="run">运行调查</button>'}</div><p>${r ? explain[r.code] : "读取仓内扫描和承运轨迹，核对同步水位，判断是否需要人工介入。"}</p>${r ? r.refs.map((v) => `<a class="ref" href="#${esc(v)}">${esc(v)}</a>`).join("") : ""}</section>
<div class="cols"><section><h3>扫描时间线</h3><ol class="timeline">${m.scans.map((s) => `<li id="scan:${esc(s.id)}"><b>${kinds[s.kind]}</b>　${esc(s.site)}<br><small>${tz(s.at)} · ${s.source === "carrier" ? "承运商" : "仓库"}</small></li>`).join("") || "无扫描记录"}</ol></section><section><h3>数据同步水位</h3><p class="muted">该时刻及以前的数据已收齐。</p>${["warehouse", "carrier"].map((s) => `<div class="row" id="wm:${s}"><span>${s === "warehouse" ? "仓库" : "承运商"}</span><span class="time">${tz(m[s + "_through"])}</span></div>`).join("")}</section></div>
${r ? `<section><details><summary>调查轨迹 · ${r.steps.length} 次只读调用</summary><ol>${r.steps.map((s) => `<li>${esc(s.title)}：返回 ${s.count} 条（${esc(s.via)}）</li>`).join("")}</ol><small>${esc(r.planner)}${r.fallback ? " · 模型不可用，已降级" : ""}</small></details></section>` : ""}
${r?.requires_review ? `<section><h3>处置建议：${esc(r.action)}</h3>${d.status === "pending" ? `<form><label>复核人　<input name="reviewer" required maxlength="40" placeholder="姓名或值班代号"></label><textarea name="note" required maxlength="300" aria-label="审批意见" placeholder="填写核实依据或驳回原因"></textarea><div class="reviewopts"><button value="approve">批准并生成工单</button><button class="secondary" value="reject">驳回建议</button></div></form>` : `<p>${d.workorder ? "本地工单 " + esc(d.workorder.id) : "建议已驳回，未创建工单。"}</p>`}</section>` : ""}
<section><details><summary>审计记录 · ${d.audit.length}</summary><ol class="audit">${d.audit.map((a) => `<li>${tz(a.at)}　${esc(a.actor)} / ${esc(a.note)}</li>`).join("")}</ol></details></section>`;
  window.dispatchEvent(
    new CustomEvent("parcel:render", { detail: d.manifest.id }),
  );
  if (r) {
    const download = document.createElement("a");
    download.className = "ref";
    download.href = "/api/cases/" + encodeURIComponent(m.id) + "/evidence";
    download.textContent = "下载调查证据包（JSON）";
    $("#detail section").append(download);
  }
  const run = $("#run");
  if (run) run.onclick = () => mutate(d.manifest.id, "run", undefined, run);
  const form = $("form");
  if (form)
    form.onsubmit = (e) => {
      e.preventDefault();
      mutate(
        d.manifest.id,
        "review",
        {
          version: d.version,
          decision: e.submitter.value,
          ...Object.fromEntries(new FormData(form)),
        },
        e.submitter,
      );
    };
}
async function mutate(target, op, data, btn) {
  btn.disabled = true;
  try {
    await api("/api/cases/" + target + "/" + op, "POST", data);
    notice(op === "run" ? "调查已保存" : "审批已记录");
  } catch (e) {
    notice(e.message);
  } finally {
    await refresh(id).catch((e) => notice(e.message));
  }
}
$("#list").onclick = (e) => {
  let b = e.target.closest("button");
  if (b) choose(b.dataset.id).catch((e) => notice(e.message));
};
$("#search").oninput = list;
$("#upload").onchange = async (e) => {
  try {
    let f = e.target.files[0];
    if (!f) return;
    if (f.size > 150000) throw Error("快照不能超过 150 KB");
    let r = await api("/api/cases", "POST", JSON.parse(await f.text()));
    await refresh(r.id);
    notice(r.created ? "快照已导入" : "快照已存在，无重复写入");
  } catch (x) {
    notice(x.message);
  } finally {
    e.target.value = "";
  }
};
refresh(new URLSearchParams(location.search).get("case")).catch((e) =>
  notice(e.message),
);
