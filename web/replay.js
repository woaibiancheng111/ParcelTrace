window.addEventListener("parcel:render", (ev) => {
  const root = document.querySelector("#detail"),
    id = ev.detail;
  const sec = document.createElement("section");
  sec.innerHTML =
    '<details><summary>假设回放：什么证据会改变结论？</summary><p class="muted">仅在内存中重算，不修改调查记录或工单。</p><div class="sim"><select aria-label="选择回放条件"><option value="pickup_received">补收揽收扫描，水位追平</option><option value="carrier_caught_up">只让承运数据水位追平</option><option value="feed_delayed">承运数据延迟 8 小时</option></select><button class="secondary">对比结论</button></div><output></output></details>';
  root.append(sec);
  const btn = sec.querySelector("button"),
    out = sec.querySelector("output");
  btn.onclick = async () => {
    btn.disabled = true;
    try {
      let r = await api("/api/cases/" + id + "/replay", "POST", {
        scenario: sec.querySelector("select").value,
      });
      out.textContent =
        r.before.label +
        " → " +
        r.after.label +
        "。" +
        r.changes.join("；") +
        "。模拟证据：" +
        r.after.refs.join(", ");
    } catch (e) {
      out.textContent = e.message;
    } finally {
      btn.disabled = false;
    }
  };
});
