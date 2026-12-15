/* 落地页脚本：首屏点阵票动效、Windows 判定、演示互动、以及从 GitHub 最新版读取下载地址与版本信息。
 * @author Env0i
 */
(() => {
  /* 5×7 点阵：数字 0–9 与冒号，和程序计划栏的点阵屏同一种样子 */
  const GLYPH = {
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    ":": ["0", "0", "1", "0", "1", "0", "0"],
  };
  const NS = "http://www.w3.org/2000/svg";
  const led = document.getElementById("led");
  const ticket = document.getElementById("ticket");
  const PITCH = 4.4;
  const R = 1.55;

  function drawLed(text) { drawLedInto(led, text, 6); }
  function drawLedInto(group, text, oy) {
    group.textContent = "";
    let col = 0;
    for (const ch of text) {
      const rows = GLYPH[ch];
      const w = rows[0].length;
      for (let y = 0; y < 7; y++) {
        for (let x = 0; x < w; x++) {
          const c = document.createElementNS(NS, "circle");
          c.setAttribute("cx", ((col + x) * PITCH + R).toFixed(2));
          c.setAttribute("cy", (y * PITCH + R + oy).toFixed(2));
          c.setAttribute("r", R);
          c.setAttribute("class", rows[y][x] === "1" ? "led-on" : "led-off");
          group.appendChild(c);
        }
      }
      col += w + 1;
    }
  }

  /* 整页只有这一处自己会动：倒数三秒，到零时最前面那张盖章，后面两张依次变成「已提交」。
   * 减少动态效果时直接停在三张都提交了的样子。 */
  const cap = document.getElementById("ticket-cap");
  const CAP_WAIT = "演示：计划里排了 3 场，都在 13:00:00 开放。";
  const CAP_DONE = "演示：开放那一刻，3 场依次提交了。";
  let timers = [];
  function later(fn, ms) { timers.push(setTimeout(fn, ms)); }
  function settle() {
    ticket.classList.add("stamped");
    later(() => ticket.classList.add("s1"), 420);
    later(() => { ticket.classList.add("s2"); cap.textContent = CAP_DONE; }, 760);
  }
  function play() {
    timers.forEach(clearTimeout);
    timers = [];
    ticket.classList.remove("stamped", "s1", "s2");
    cap.textContent = CAP_WAIT;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      drawLed("00:00");
      ticket.classList.add("stamped", "s1", "s2");
      cap.textContent = CAP_DONE;
      return;
    }
    let left = 3;
    drawLed("00:0" + left);
    const tick = () => {
      left -= 1;
      drawLed("00:0" + left);
      if (left > 0) later(tick, 1000);
      else later(settle, 180);
    };
    later(tick, 1000);
  }
  play();
  document.getElementById("replay").addEventListener("click", play);
  ticket.addEventListener("click", play);

  /* 只有 Windows 电脑能用：同学多半在手机聊天软件里点开链接，这时把下载按钮换成「复制网页地址」。
   * 预览时可以用 ?as=phone / ?as=pc 强制看两种样子。 */
  const params = new URLSearchParams(location.search);
  const forced = params.get("as");
  const ua = navigator.userAgent;
  const onWindowsPc = /Windows NT/.test(ua) && !/Mobile|Phone/.test(ua);
  if (forced === "phone" || (forced !== "pc" && !onWindowsPc)) document.body.classList.add("on-phone");

  /* 复制网页地址：带一句说明，粘给「文件传输助手」也看得懂。微信、QQ 里剪贴板接口常被拦，
   * 先退回 execCommand，再不行就露出一个只读框让人长按全选。 */
  const shareText = () => "Admit 二课报名小工具，回电脑用浏览器打开下载：" + location.href.split("?")[0].split("#")[0];
  function legacyCopy(text) {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    area.remove();
    return ok;
  }
  document.querySelectorAll(".js-copy").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const text = shareText();
      let ok = false;
      try { await navigator.clipboard.writeText(text); ok = true; } catch (e) { ok = legacyCopy(text); }
      if (ok) { btn.textContent = "已复制，发到电脑上打开"; return; }
      const box = btn.parentElement && btn.parentElement.querySelector(".copy-box");
      if (box) {
        box.hidden = false;
        box.value = text;
        box.focus();
        box.select();
      }
      btn.textContent = "没能自动复制，长按下面的框全选";
    });
  });

  /* 从 GitHub 最新版本读直链与版本大小：不写死版本号，30 分钟本地缓存防止宿舍共用出口撞限流；
   * 失败、超时或 ?offline=1 时保持静态兜底指向 Releases 页面，不弹错误。 */
  const RELEASE_API = "https://api.github.com/repos/Env0i/admit/releases/latest";
  const RELEASE_CACHE_KEY = "admit_latest_release_v1";
  const RELEASE_CACHE_MS = 30 * 60 * 1000;
  const RELEASE_TIMEOUT_MS = 4000;
  const ASSET_RULES = {
    installer: /^campus-activity-watch-installer-v[\d.]+-win-x64\.exe$/,
    standalone: /^campus-activity-watch-v[\d.]+-win-x64\.exe$/,
    zip: /^campus-activity-watch-v[\d.]+-win-x64\.zip$/,
    manifest: /^manifest\.json$/,
  };

  function formatMb(bytes) {
    return (bytes / (1024 * 1024)).toFixed(1);
  }
  function formatUpdated(publishedAt) {
    const ts = Date.parse(publishedAt || "");
    if (!Number.isFinite(ts)) return "";
    const days = Math.max(0, Math.floor((Date.now() - ts) / 86400000));
    return days === 0 ? "今天更新" : days + " 天前更新";
  }
  function parseRelease(raw) {
    if (!raw || typeof raw !== "object") return null;
    const version = String(raw.tag_name || "").replace(/^v/i, "").trim();
    const list = Array.isArray(raw.assets) ? raw.assets : [];
    const assets = {};
    Object.keys(ASSET_RULES).forEach((key) => {
      const hit = list.find((a) => a && typeof a.name === "string" && ASSET_RULES[key].test(a.name));
      if (hit && typeof hit.browser_download_url === "string" && hit.browser_download_url.startsWith("https://github.com/Env0i/admit/releases/") && typeof hit.size === "number" && hit.size > 0) {
        assets[key] = { url: hit.browser_download_url, size: hit.size };
      }
    });
    return { version, published_at: raw.published_at || "", assets };
  }
  function readReleaseCache() {
    try {
      const raw = localStorage.getItem(RELEASE_CACHE_KEY);
      if (!raw) return null;
      const saved = JSON.parse(raw);
      if (!saved || Date.now() - saved.saved_at > RELEASE_CACHE_MS) return null;
      return saved.data || null;
    } catch (e) {
      return null;
    }
  }
  function writeReleaseCache(data) {
    try {
      localStorage.setItem(RELEASE_CACHE_KEY, JSON.stringify({ saved_at: Date.now(), data }));
    } catch (e) { /* 无痕模式或禁用存储时忽略 */ }
  }
  function applyRelease(info) {
    if (!info || !info.assets) return;
    Object.keys(ASSET_RULES).forEach((key) => {
      const asset = info.assets[key];
      if (!asset) return;
      const mb = formatMb(asset.size);
      document.querySelectorAll('[data-asset="' + key + '"]').forEach((el) => {
        el.setAttribute("href", asset.url);
        if (el.dataset.sizeLabel) el.textContent = el.dataset.sizeLabel + "（" + mb + " MB）";
      });
    });
    const inst = info.assets.installer;
    const heroVer = document.getElementById("hero-ver");
    if (heroVer && info.version && inst) {
      const age = formatUpdated(info.published_at);
      const parts = [info.version + " 安装版 " + formatMb(inst.size) + " MB"];
      if (age) parts.push(age);
      parts.push("需要 Windows 10 或 11（64 位）。");
      heroVer.textContent = parts.join("，");
    }
  }
  async function loadLatestRelease() {
    if (params.get("offline") === "1") return;
    const cached = readReleaseCache();
    if (cached) { applyRelease(cached); return; }
    const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), RELEASE_TIMEOUT_MS) : null;
    try {
      const resp = await fetch(RELEASE_API, {
        headers: { Accept: "application/vnd.github+json" },
        signal: ctrl ? ctrl.signal : undefined,
      });
      if (!resp.ok) return;
      const info = parseRelease(await resp.json());
      if (!info) return;
      writeReleaseCache(info);
      applyRelease(info);
    } catch (e) { /* 超时或断网时安静退回 Releases 页面 */ }
    finally { if (timer) clearTimeout(timer); }
  }
  loadLatestRelease();

  /* 「我的二课」的小刻度尺：同一把尺子画得分与学校最低分，点按钮补分，到线就转绿。
   * 只说「到了最低分」，不替学校下合格结论。 */
  const ms = document.getElementById("mini-score");
  if (ms) {
    const msRows = [...ms.querySelectorAll(".ms-row")];
    const totalEl = document.getElementById("ms-total");
    const baseTotal = totalEl ? Number(totalEl.textContent) : 83;
    const verdict = document.getElementById("ms-verdict");
    const resetBtn = ms.querySelector(".ms-reset");
    const start = msRows.map((r) => Number(r.dataset.v));
    function paintScore() {
      let short = 0;
      let delta = 0;
      msRows.forEach((r, i) => {
        const v = Number(r.dataset.v), min = Number(r.dataset.min), max = Number(r.dataset.max);
        delta += v - start[i];
        r.querySelector("i").style.width = Math.min(100, (v / max) * 100) + "%";
        r.querySelector("em").style.left = (min / max) * 100 + "%";
        const ok = v >= min;
        if (!ok) short += 1;
        r.classList.toggle("short", !ok);
        r.classList.toggle("added", ok && v > start[i]);
        r.querySelector(".ms-val").textContent = ok ? v + " 分" : v + " 分，还差 " + (min - v);
        const add = ms.querySelector('[data-add="' + r.dataset.cat + '"]');
        if (add) add.disabled = ok;
      });
      if (totalEl) totalEl.textContent = (baseTotal + delta).toFixed(1);
      verdict.textContent = short ? "还有 " + short + " 类没到最低分" : "八类都到最低分了";
      verdict.classList.toggle("ok", !short);
      resetBtn.hidden = delta === 0;
    }
    ms.addEventListener("click", (e) => {
      const add = e.target.closest("[data-add]");
      if (add) {
        const row = ms.querySelector('.ms-row[data-cat="' + add.dataset.add + '"]');
        row.dataset.v = Number(row.dataset.v) + 2;
      } else if (e.target === resetBtn) {
        msRows.forEach((r, i) => { r.dataset.v = start[i]; });
      } else return;
      paintScore();
    });
    paintScore();
  }

  /* 「从勾选到报上」右边的小演示：用户自己点才动。撞时间的场次当场拦住；
   * 开始后把北京时间快进到开放前 5 秒，倒数到零逐场出结果，左边步骤跟着亮。 */
  const demo = document.getElementById("demo");
  if (demo) {
    const ACTS = {
      a: { name: "心理健康工作坊", open: 13 * 60, day: 3, from: 14 * 60, to: 15.5 * 60 },
      b: { name: "简历门诊", open: 13 * 60, day: 4, from: 10 * 60, to: 11.5 * 60 },
      c: { name: "宿舍文化节布置", open: 16.5 * 60, day: 3, from: 15 * 60, to: 16 * 60 },
      d: { name: "图书馆志愿整理", open: 16.5 * 60, day: 5, from: 9 * 60, to: 11 * 60 },
    };
    const ORDER = ["a", "b", "c", "d"];
    const picked = new Set();
    const rows = {};
    demo.querySelectorAll(".act").forEach((el) => { rows[el.dataset.id] = el; });
    const steps = document.querySelectorAll(".steps li");
    const stepsBox = document.querySelector(".steps");
    const ledG = document.getElementById("demo-led");
    const plan = document.getElementById("demo-plan");
    const count = document.getElementById("demo-count");
    const next = document.getElementById("demo-next");
    const go = document.getElementById("demo-go");
    const clock = demo.querySelector(".demo-clock .num");
    let phase = "pick";
    let demoTimers = [];
    const hhmm = (m) => String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
    const clash = (x, y) => x.day === y.day && x.from < y.to && y.from < x.to;

    function setStep(n) {
      stepsBox.classList.add("live");
      steps.forEach((li, i) => { li.classList.toggle("on", i === n); li.classList.toggle("done", i < n); });
    }
    function paint() {
      ORDER.forEach((id) => {
        const row = rows[id];
        const other = [...picked].find((p) => p !== id && clash(ACTS[id], ACTS[p]));
        const blocked = !picked.has(id) && !!other;
        row.classList.toggle("picked", picked.has(id));
        row.classList.toggle("blocked", blocked);
        row.querySelector("input").checked = picked.has(id);
        row.querySelector("input").disabled = blocked || phase !== "pick";
        if (phase === "pick") row.querySelector(".act-warn").textContent = blocked ? "和「" + ACTS[other].name + "」撞时间，不能同时报" : "";
      });
      const list = ORDER.filter((id) => picked.has(id));
      count.textContent = "已选 " + list.length + " 场";
      if (phase === "pick") {
        plan.innerHTML = list.map((id) => "<li><span>" + ACTS[id].name + "</span><em>等 " + hhmm(ACTS[id].open) + "</em></li>").join("");
        const first = list.length ? Math.min(...list.map((id) => ACTS[id].open)) : null;
        next.textContent = first === null ? "还没选场次" : "下一批 " + hhmm(first) + " 开放";
        drawLedInto(ledG, list.length ? "00:05" : "00:00", 0);
        go.disabled = !list.length;
        go.textContent = "开始报名计划";
        setStep(list.length ? 1 : 0);
      }
    }
    function start() {
      phase = "wait";
      const list = ORDER.filter((id) => picked.has(id));
      const first = Math.min(...list.map((id) => ACTS[id].open));
      const batch = list.filter((id) => ACTS[id].open === first);
      paint();
      go.disabled = true;
      go.textContent = "计划进行中";
      setStep(2);
      let left = 5;
      const tickOnce = () => {
        drawLedInto(ledG, "00:0" + left, 0);
        const t = first * 60 - left;
        clock.textContent = hhmm(Math.floor(t / 60)) + ":" + String(t % 60).padStart(2, "0");
        if (left > 0) { left -= 1; demoTimers.push(setTimeout(tickOnce, 1000)); return; }
        setStep(3);
        batch.forEach((id) => { const li = plan.children[list.indexOf(id)]; li.className = "busy"; li.querySelector("em").textContent = "提交中…"; });
        /* 第二场先「没回应」再重试报上：演示里也照实给出重试，不假装每次一发即中 */
        let settled = 0;
        const settleOne = (id) => {
          const li = plan.children[list.indexOf(id)];
          const done = (note) => {
            li.className = "ok";
            li.querySelector("em").textContent = "已报上";
            rows[id].classList.add("ok");
            rows[id].querySelector(".act-warn").textContent = note;
            settled += 1;
            if (settled === batch.length) finish(batch.length, list.length - batch.length);
          };
          if (id === "b") {
            li.querySelector("em").textContent = "没回应，重试…";
            demoTimers.push(setTimeout(() => done("第 2 次提交报上，" + hhmm(first) + ":01"), 560));
          } else {
            done("已报上，" + hhmm(first) + ":00 提交");
          }
        };
        demoTimers.push(setTimeout(() => {
          batch.forEach((id, i) => demoTimers.push(setTimeout(() => settleOne(id), i * 260)));
        }, 600));
      };
      tickOnce();
    }
    function finish(done, later) {
      phase = "done";
      setStep(4);
      next.textContent = later ? "还有 " + later + " 场等后面的批次" : "这一批都提交了";
      go.disabled = false;
      go.textContent = "重来一遍";
    }
    function reset() {
      demoTimers.forEach(clearTimeout);
      demoTimers = [];
      picked.clear();
      picked.add("a").add("b");
      ORDER.forEach((id) => rows[id].classList.remove("ok"));
      clock.textContent = "12:59:55";
      phase = "pick";
      paint();
      stepsBox.classList.remove("live");
      steps.forEach((li) => li.classList.remove("on", "done"));
    }
    demo.addEventListener("change", (e) => {
      const row = e.target.closest(".act");
      if (!row || phase !== "pick") return;
      if (e.target.checked) picked.add(row.dataset.id); else picked.delete(row.dataset.id);
      paint();
    });
    go.addEventListener("click", () => { if (phase === "pick") start(); else if (phase === "done") reset(); });
    picked.add("a").add("b");
    paint();
    stepsBox.classList.remove("live");
    steps.forEach((li) => li.classList.remove("on", "done"));
  }

  /* 截图灯箱与 SHA-256 核对命令复制 */
  const lightbox = document.getElementById("lightbox");
  const lbImg = document.getElementById("lb-img");
  const lbCap = document.getElementById("lb-cap");
  const lbClose = document.getElementById("lb-close");
  function openLightbox(trigger) {
    const src = trigger && trigger.dataset.lightbox;
    if (!src) return;
    const cap = trigger.dataset.caption || "";
    if (!lightbox || typeof lightbox.showModal !== "function") {
      window.open(src, "_blank", "noopener");
      return;
    }
    lbImg.src = src;
    lbImg.alt = cap;
    lbCap.textContent = cap;
    lightbox.showModal();
  }
  document.addEventListener("click", (e) => {
    const trigger = e.target.closest("[data-lightbox]");
    if (trigger) {
      if (trigger.tagName === "A") e.preventDefault();
      openLightbox(trigger);
      return;
    }
    const copyBtn = e.target.closest(".sha-copy");
    if (copyBtn) {
      const cmd = copyBtn.dataset.copy || "";
      if (!cmd) return;
      (async () => {
        let ok = false;
        try { await navigator.clipboard.writeText(cmd); ok = true; } catch (err) { ok = legacyCopy(cmd); }
        if (ok) {
          copyBtn.textContent = "已复制";
          setTimeout(() => { copyBtn.textContent = "复制命令"; }, 2000);
        }
      })();
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    const zoomEl = e.target.closest(".zoomable[data-lightbox]");
    if (!zoomEl) return;
    e.preventDefault();
    openLightbox(zoomEl);
  });
  if (lightbox && lbClose) {
    lbClose.addEventListener("click", () => lightbox.close());
    lightbox.addEventListener("click", (e) => {
      if (e.target === lightbox) lightbox.close();
    });
  }

  /* 课表小样：一周的课画成灰块，勾选的活动画成琥珀票签，重叠时段打斜纹；
   * 撞课时卡片第四行照程序的写法提示「和周X第 N–M 节「课名」重叠 N 分钟」，只提醒、不拦勾选。 */
  const tt = document.getElementById("tt-chart");
  if (tt) {
    const DAY0 = 8 * 60, SPAN = 13 * 60;
    const DAYS = ["周一", "周二", "周三", "周四", "周五"];
    const P = { "1–2": ["08:00", "09:35"], "3–4": ["10:05", "11:40"], "5–6": ["14:00", "15:35"],
      "7–8": ["15:55", "17:30"], "9–10": ["18:30", "20:05"] };
    const COURSES = [
      [0, "1–2", "大学英语"], [0, "5–6", "管理学原理"],
      [1, "3–4", "高等数学"], [1, "9–10", "形势与政策"],
      [2, "1–2", "会计学基础"], [2, "7–8", "高等数学"],
      [3, "1–2", "大学英语"], [3, "5–6", "体育"],
      [4, "3–4", "管理学原理"],
    ];
    const ACTS = {
      xl: { day: 2, from: "15:30", to: "17:00", name: "心理健康工作坊" },
      jl: { day: 3, from: "10:00", to: "11:30", name: "简历门诊" },
      ss: { day: 0, from: "19:00", to: "20:30", name: "宿舍文化节布置" },
    };
    const GOT = { day: 4, from: "14:00", to: "16:00", name: "图书馆志愿整理" };
    const min = (t) => { const [h, m] = t.split(":").map(Number); return h * 60 + m; };
    const pos = (a, b) => "left:" + ((min(a) - DAY0) / SPAN * 100).toFixed(3) + "%;width:" + ((min(b) - min(a)) / SPAN * 100).toFixed(3) + "%";
    const esc = (t) => t.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

    function clashOf(act) {
      for (const [d, per, name] of COURSES) {
        if (d !== act.day) continue;
        const a = Math.max(min(act.from), min(P[per][0])), b = Math.min(min(act.to), min(P[per][1]));
        if (b > a) return { per, name, a, b };
      }
      return null;
    }
    const hhmm = (m) => String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");

    /* 手机上课表要横向滑动：把刚勾上的那场（初次打开时是撞课的那场）挪进视野 */
    function revealAct(id) {
      const box = tt.parentElement;
      const el = id && tt.querySelector('.tt-act[data-act="' + id + '"]');
      if (!el || box.scrollWidth <= box.clientWidth) return;
      /* 居中时扣掉固定的星期列，挪到星期列右边那块可见区的正中 */
      const day = tt.querySelector(".tt-lane > b");
      const stick = day ? day.offsetWidth : 0;
      const x = el.getBoundingClientRect().left - tt.getBoundingClientRect().left;
      box.scrollLeft = Math.max(0, x - stick - (box.clientWidth - stick) / 2 + el.offsetWidth / 2);
    }
    function paintSched() {
      const picked = [...document.querySelectorAll(".sched-picks .act")].filter((el) => el.querySelector("input").checked).map((el) => el.dataset.act);
      let html = '<div class="tt-axis"><span></span><div class="tt-ticks">';
      for (let h = 8; h <= 20; h += 2) html += '<i style="left:' + ((h * 60 - DAY0) / SPAN * 100).toFixed(3) + '%">' + String(h).padStart(2, "0") + ":00</i>";
      html += "</div></div>";
      let clashes = 0;
      DAYS.forEach((label, d) => {
        html += '<div class="tt-lane"><b>' + label + '</b><div class="tt-track">';
        for (const [cd, per, name] of COURSES) {
          if (cd !== d) continue;
          html += '<span class="tt-course" title="' + esc(name + "，第 " + per + " 节 " + P[per][0] + "–" + P[per][1]) + '" style="' + pos(P[per][0], P[per][1]) + '"><em>' + per + "</em><span>" + esc(name) + "</span></span>";
        }
        for (const id of picked) {
          const act = ACTS[id];
          if (act.day !== d) continue;
          const c = clashOf(act);
          if (c) { clashes += 1; html += '<span class="tt-ovl" aria-hidden="true" style="' + pos(hhmm(c.a), hhmm(c.b)) + '"></span>'; }
          html += '<span class="tt-act' + (c ? " clash" : "") + '" data-act="' + id + '" title="' + esc(act.name + "，" + act.from + "–" + act.to + (c ? "，撞课" : "，已勾选")) + '" style="' + pos(act.from, act.to) + '">' + esc(act.name) + "</span>";
        }
        if (GOT.day === d) html += '<span class="tt-act got" title="' + esc(GOT.name + "，" + GOT.from + "–" + GOT.to + "，已报名") + '" style="' + pos(GOT.from, GOT.to) + '">' + esc(GOT.name) + "</span>";
        html += "</div></div>";
      });
      tt.innerHTML = html;
      /* 只有真要横滑时才让滑动区接键盘焦点 */
      const box = tt.parentElement;
      if (box.scrollWidth > box.clientWidth) box.tabIndex = 0; else box.removeAttribute("tabindex");
      document.querySelectorAll(".sched-picks .act").forEach((el) => {
        const on = el.querySelector("input").checked;
        const c = on ? clashOf(ACTS[el.dataset.act]) : null;
        el.classList.toggle("picked", on);
        el.classList.toggle("clashing", !!c);
        el.querySelector(".act-clash").textContent = c ? "和" + DAYS[ACTS[el.dataset.act].day] + "第 " + c.per + " 节「" + c.name + "」重叠 " + (c.b - c.a) + " 分钟" : "";
      });
      const n = picked.length + 1;
      document.getElementById("tt-sum").innerHTML = "这周 " + COURSES.length + " 节课，" + n + " 场活动" +
        (clashes ? '，<span class="bad">撞课 ' + clashes + " 场</span>" : "，没有撞课");
    }
    drawLedInto(document.getElementById("tt-led"), "14", 0);
    document.querySelectorAll(".sched-picks input").forEach((el) => el.addEventListener("change", () => {
      paintSched();
      if (el.checked) revealAct(el.closest(".act").dataset.act);
    }));
    paintSched();
    revealAct("xl");
  }
})();
