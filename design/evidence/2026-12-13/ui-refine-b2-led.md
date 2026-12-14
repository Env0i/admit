# 界面精修第二批：计划栏点阵只显示真实倒计时（2026-12-13）

@author Env0i

## 结论

- 决策 014「2026-12-13 修订」里「LED 只显示真实倒计时」一条已落到 `local/ui/features/plan/view-led.js` 与 `state-led.js`，原型 Main 画板、`docs/UI_SPEC.md`、`design/specs/copywriting.md` 同步。
- 真窗口（`--demo`，1280×800）逐个复看：
  - 空闲、目标已开放：点阵倒数离截止，小字「离截止 <截止时刻>」；
  - 勾一场或两场已开放：取勾选里最早的截止；
  - 已开放加未开放：照旧「下一批开放 <时刻>」；
  - 运行中点阵照旧。
- 原型 `Normal.dc.html` 空闲态显示「离截止 18:00:00」，与代码一致。
- `test_ui_reliability.py` 的 `NextOpenConsistencyTests`：原有一条断言按决策从 `00:00:00 / 现在` 改为倒数自己的截止，另加三条（没有截止收起点阵且补上截止后恢复、最早截止与最后 10 秒转红、截止都过了写「报名已截止」）；四条在旧代码上都红、新代码上都绿。
- 本机 39 个测试文件逐个全绿；ruff、mypy、代码形状、compileall 通过；发版审计 1 项是已知的环境失败，与本批无关。

## 复现

- `py -3.12 -m unittest discover -s local/tests/screens -p "test_ui_reliability.py" -k NextOpen -v`
- `py -3.12 local/app.py --demo`，不勾活动看计划栏点阵与小字；再分别勾已开放、已开放加未开放的场次对照。

## 没覆盖到的

- 「已开放又没有截止时间」与「勾的场次截止都已过」两种情况演示数据里没有，只由上面的用例覆盖，没在真窗口里看到。
- 手机页（`local/ui/m/`）的点阵本批不动，仍显示「已开放，可以立即报名 现在」。
- 中档底栏副标题（取自 `#countdown`）仍写「现在开放 · 同时提交 N 场」，留给第五批中档一起改。
