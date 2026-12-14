# 界面精修第三批撤回：活动卡片恢复原有层数（2026-12-13）

@author Env0i

## 结论

- 用户在真窗口看过宽档两行卡片，嫌太窄、太挤，要求恢复三行。已撤回：`styles.css` 里宽档两行的整块网格规则、签到签退格的 `att` 标记、原型 Main 的 `.list.wide` 规则与 `wide` 类、`docs/UI_SPEC.md` 的「宽档两行」一条。
- 保留：简介入口「ⓘ」图标（悬停「活动简介」），与行数无关。
- 决策 014 修订里卡片一条、方向稿的卡片一节与第 3 步各补一句撤回说明；课表冲突软提示改成各档都放进第四层提示行。CHANGELOG 未发布一节那一条改写成只讲 ⓘ。
- 真窗口（`--demo`，1280×800）：卡片照旧四层（`display: flex`，高 96），第三层四格（举办、地点、签到、签退）都在。
- `test_ui_main_window.py` 里第三批加的那条用例改成只守 ⓘ 简介按钮（`test_card_desc_button_is_info_icon`）。
- 本机 39 个测试文件逐个全绿；ruff、mypy、代码形状、compileall 通过；发版审计 1 项是已知的环境失败。

## 复现

- `py -3.12 -m unittest discover -s local/tests/screens -p "test_ui_main_window.py" -k desc_button_is_info -v`
- `py -3.12 local/app.py --demo`，1280 宽看卡片层数。

## 没覆盖到的

- 第三批台账（`ui-refine-b3-cards.md`）是当时的过程记录，不追改。
