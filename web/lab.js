"use strict";
const el = (id) => document.getElementById(id);
const safe = (x) =>
  String(x ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
let current = null,
  busy = false;
async function req(path, method = "GET", body) {
  const r = await fetch("/api/reconcile" + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    const j = await r.json();
    throw Error(
      typeof j.detail === "string" ? j.detail : "请求失败 " + r.status,
    );
  }
  return r.json();
}
function render(s) {
  current = s;
  const last = s.history.at(-1),
    lost = s.gaps.map(([a, b]) => (a === b ? a : a + "–" + b)).join("、");
  el("body").innerHTML =
    '<section><div class="line"><h2>' +
    safe(s.batch) +
    '</h2><span class="pill">' +
    (s.published ? "完整 · 已发布" : "未齐 · 禁止发布") +
    '</span></div><p class="identity">会话 ' +
    safe(s.id) +
    " / v" +
    s.version +
    ' · <a target="_blank" rel="noopener" href="/api/reconcile/' +
    s.id +
    '/ledger">查看封账清单与分片原文</a></p><div class="packets">' +
    Array.from(
      { length: s.total },
      (_, i) =>
        '<span class="' +
        (s.received.includes(i + 1) ? "ok" : "lost") +
        '" title="' +
        (s.received.includes(i + 1) ? "已验证" : "缺失") +
        '">' +
        (i + 1) +
        "</span>",
    ).join("") +
    "</div><p>已验证 <b>" +
    s.received.length +
    " / " +
    s.total +
    "</b>　" +
    (lost ? "缺口：" + lost : "无缺口") +
    `</p><p>连续验证至第 ${s.watermark} 片，剩余 ${s.remaining_requests} 次补取（不含重试）` +
    "</p>" +
    (s.published
      ? ""
      : '<div class="actions"><button class="action" id="one">补取下一段</button><button class="secondary" id="all">连续补取至完成或出错</button></div>') +
    "</section><section><h2>运单发布门禁</h2>" +
    s.cases
      .map(
        (c) =>
          '<div class="row"><b>' +
          safe(c.parcel) +
          "</b><span>" +
          safe(c.route) +
          "</span>" +
          (c.case_id
            ? '<a href="/?case=' +
              encodeURIComponent(c.case_id) +
              '">调查运单</a>'
            : "<small>等待整批验证</small>") +
          "</div>",
      )
      .join("") +
    '</section><section><h2>接收与补取记录</h2><ol class="history">' +
    s.history
      .map(
        (e) =>
          "<li><b>" +
          safe(
            {
              receive: "接收",
              blocked: "拒收",
              recover: "补取",
              publish: "发布",
            }[e.outcome],
          ) +
          "</b>　" +
          (e.lo ? "#" + e.lo + "–" + e.hi + "　" : "") +
          safe(e.note) +
          "</li>",
      )
      .join("") +
    "</ol></section>";
  questions();
  el("status").textContent =
    last.outcome === "blocked"
      ? "本轮未推进：" + last.note + "。已验证的分片仍保留。"
      : "";
  if (el("one")) el("one").onclick = () => work(() => steps(false));
  if (el("all")) el("all").onclick = () => work(() => steps(true));
}
async function sessions() {
  const rows = await req("");
  el("history").innerHTML =
    '<option value="">选择已保存的会话</option>' +
    rows
      .map(
        (r) =>
          '<option value="' +
          safe(r.id) +
          '">' +
          safe(r.id.slice(0, 8)) +
          " / " +
          (r.published ? "已发布" : "进行中") +
          "</option>",
      )
      .join("");
  if (current) el("history").value = current.id;
  return rows;
}
async function steps(loop) {
  do {
    const s = await req(
      "/" + current.id + "/step?version=" + current.version,
      "POST",
    );
    render(s);
    if (s.published || s.history.at(-1).outcome === "blocked") break;
  } while (loop);
  await sessions();
}
async function work(fn) {
  if (busy) return;
  busy = true;
  el("open").disabled = true;
  el("history").disabled = true;
  try {
    await fn();
  } catch (e) {
    if (current) {
      try {
        render(await req("/" + current.id));
      } catch {}
    }
    el("status").textContent = e.message;
  } finally {
    busy = false;
    el("open").disabled = false;
    el("history").disabled = false;
  }
}
el("open").onclick = () =>
  work(async () => {
    render(await req("", "POST", { mode: el("mode").value }));
    await sessions();
  });
el("history").onchange = () => {
  if (el("history").value)
    work(async () => render(await req("/" + el("history").value)));
};
work(async () => {
  const rows = await sessions();
  if (rows.length) {
    render(await req("/" + rows[0].id));
    el("history").value = current.id;
  }
});
