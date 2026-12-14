# 界面精修第一批：颜色、焦点、禁用态（2026-12-13）

@author Env0i

## 结论

- 决策 014「2026-12-13 修订」里颜色每色一义、焦点环跟着底色走、禁用按钮看得清三项已落到 `local/ui/styles.css`，原型 Main 与 Polish 画板、`design/specs/component-polish.md` 同步。
- 真窗口（`--demo`，1280×800）主界面、设置、我的二课、帮助、勾选、运行中、停止确认七个状态逐个检查：所有可见可聚焦控件的焦点色与所在底色对比度都 ≥ 3:1，没有一项不达标（每个状态 55～87 个控件）。
- 截图复看：开放中为绿、报后不可退为红、立即报名 / 补分等标签中性；计划栏里停止确认对话框的按钮是墨色焦点框；成绩条刻度改墨灰。
- 本机 39 个测试文件逐个全绿；ruff、mypy、代码形状、compileall 通过；发版审计 1 项是已知的环境失败，与本批无关。

## 复现

1. 启动演示窗口并打开调试端口：`WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS="--remote-debugging-port=9333" py -3.12 local/app.py --demo`
2. 经调试端口在页面里执行下面这段，返回 `low=0` 即通过；切到设置、二课、帮助、运行中、停止确认后各执行一次。

```js
(() => {
  const rgb = (s) => { const m = s.match(/[\d.]+/g); return m ? m.map(Number) : null; };
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const probe = document.createElement("i"); document.body.appendChild(probe);
  const resolve = (v) => { probe.style.color = v; return rgb(getComputedStyle(probe).color); };
  const bgOf = (el) => { for (let n = el; n && n.nodeType === 1; n = n.parentElement) { const c = rgb(getComputedStyle(n).backgroundColor); if (c && (c.length < 4 || c[3] > 0.5)) return c; } return [255, 255, 255]; };
  const bad = []; let n = 0;
  document.querySelectorAll('button, a[href], input, select, textarea, [tabindex]:not([tabindex="-1"]), summary').forEach((el) => {
    const rc = el.getBoundingClientRect(); if (!rc.width || !rc.height || getComputedStyle(el).visibility === "hidden" || el.closest("[hidden]")) return;
    n += 1;
    const r = ratio(resolve(getComputedStyle(el).getPropertyValue("--focus").trim() || "#000"), bgOf(el.parentElement || el));
    if (r < 3) bad.push((el.id ? "#" + el.id : el.className || el.tagName) + " " + r.toFixed(2));
  });
  probe.remove();
  return "visible=" + n + " low=" + bad.length + " " + bad.slice(0, 12).join(" | ");
})()
```

## 没覆盖到的

- 手机页（`local/ui/m/`）不在本批，焦点色与禁用态照旧。
- 列表卡签到签退「待确认」的黄褐、冲突气泡两条时间条的琥珀与蓝留给第三、四批。
- 断行与窄档（720～1039）只看了 900 宽一张截图，没逐个状态复看。
