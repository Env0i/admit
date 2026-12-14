# 新方案提案（proposals/）

> 本目录只存**尚未进入实现计划**的新方案。它是「想法区」，不是路线图：
> 任何文档在实现落地前都不代表现有功能，不得写进 flows / specs，更不得让用户误以为已经存在。

## 每份提案必须写清

1. **状态**：proposed（本目录只有这一种状态；确认后迁出）
2. **目标**：想解决什么问题、给谁
3. **非目标**：明确不做什么，防止范围漂移
4. **方案概述**：方向轮廓与已验证的前置事实（备选想法阶段不预先锁死具体交互细节、视觉稿或代码模块落点，留待正式立项设计与实现阶段展开）
5. **待确认问题**：需要用户 / 产品拍板的点
6. **转入 decisions 的条件**：什么信号出现时升级为正式决策并拆实现计划

## 目录

| 提案 | 状态 |
|---|---|
| [replayable-product-tour.md](replayable-product-tour.md) 可重播分步功能引导 | proposed（尚未实现） |
| [auto-relogin-failure-notice.md](auto-relogin-failure-notice.md) 自动登录失败后怎么告知用户 | proposed（尚未实现） |
| [auto-join-rules.md](auto-join-rules.md) 按规则自动加入报名计划（开放前可撤销） | proposed（已写入决策 019，待实现） |
| [engineering-refactor.md](engineering-refactor.md) 代码工程化重构：状态机、单一规则与模块边界 | proposed（方向已定，1.2.2 发版后审计再定计划） |
| [python-type-architecture.md](python-type-architecture.md) Python 类型体系与契约工程化对齐（含 P0 卫生支线） | proposed（待审定并分批执行） |
| [course-schedule-view.md](course-schedule-view.md) 课表展示（桌面端实时周课表 + 上课冲突软提示） | proposed（纳入阶段 2 内测主线，待 E 节后立项设计） |
| [post-refactor-roadmap.md](post-refactor-roadmap.md) 重构后的高层迭代路线（2.0.0 对外推广与桌面端主线） | proposed（高层路线总览：E 节收口 → 内测课表与 UI 打磨 → 2.0.0 改名首发） |
| [ui-refine-2026-12.md](ui-refine-2026-12.md) 界面精修方向稿（颜色语义、计划栏 LED 规则、卡片与设置层级） | proposed（方向 A 已定并写入决策 014，分五批落地中） |

## 生命周期

```
proposed ──用户确认方案──▶ 拆实现计划 ──实现+验收──▶ 决策记入 decisions/，本目录文件删除或归档
   │
   └──被否决──▶ 标记 rejected（保留一个月供追溯，之后删除）
```
