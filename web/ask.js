"use strict";
function questions() {
  const host = document.createElement("section");
  el("body").append(host);
  host.innerHTML =
    '<h2>交班查询</h2><p>先看系统把问题理解成什么，再看分片证据。不支持查费用或执行赔付。</p><form><label for="question">你要交接什么问题？</label><input id="question" maxlength="200" required placeholder="这批里哪些运单还没有承运扫描？"><button class="action">解析问题</button></form><p>或直接选择固定查询（无需模型）：</p><div class="actions" id="presets"></div><div id="answer" role="status"></div>';
  const presets = {
    missing_packets: "缺哪些分片",
    recovered_receipts: "补回了哪些扫描",
    no_carrier_scan: "哪些运单仍未揽收",
    transit_seen: "哪些运单已有轨迹",
  };
  async function query(body) {
    const target = el("answer");
    target.textContent = "查询中…";
    try {
      const a = await req("/" + current.id + "/ask", "POST", body);
      target.innerHTML =
        "<p><b>查询解释</b>　" +
        safe(a.plan) +
        "（" +
        (a.source === "model" ? "模型解析" : "固定查询") +
        "）</p><p>" +
        safe(a.message) +
        "</p><ul>" +
        a.rows
          .map(
            (r) =>
              "<li><b>" + safe(r.item) + "</b>　" + safe(r.basis) + "</li>",
          )
          .join("") +
        '</ul><a target="_blank" rel="noopener" href="' +
        safe(a.evidence) +
        '">核对清单与分片</a>';
      if (a.needs_confirmation) {
        const b = document.createElement("button");
        b.className = "action";
        b.textContent = "确认含义，查询运单或分片";
        b.onclick = () => work(() => query({ intent: a.intent }));
        target.append(b);
      }
    } catch (e) {
      target.textContent = e.message;
    }
  }
  for (const [k, v] of Object.entries(presets)) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "secondary";
    b.textContent = v;
    b.onclick = () => work(() => query({ intent: k }));
    el("presets").append(b);
  }
  host.querySelector("form").onsubmit = (e) => {
    e.preventDefault();
    work(() => query({ question: el("question").value.trim() }));
  };
}
