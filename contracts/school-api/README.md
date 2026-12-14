# 学校接口契约样例（脱敏）

本目录只放**接口形状**：字段名、类型、状态取值。真实活动名、地点、组织单位、人名、
工号与经纬度都已替换，id 一律用 32 位明显假值。

用途：本机版（`local/`）与服务器版（`server/`）的测试共用同一份真实形状，
防止两边对同一个接口的字段假设各写一套。读取这些样例的测试在 B 计划
（`20261103-arch-b-core`）里，本计划只提供数据。

## 文件与来源

| 文件 | 对应接口 | 取得日期与证据 |
|---|---|---|
| `list-activity.items.json` | `POST /dr/api/rjyHd/listActivity` 的条目数组，**映射后**形状（每条 18 字段，字段名是程序内部的 `sign_start` 等） | 2026-11-03，`design/evidence/2026-11-02/live-check.md` 第三十一节 |
| `list-activity.raw-item.json` | 同一接口的**单条原始条目**（11 字段，字段名是学校的 `bmkssj` 等） | 2026-11-04，用户实测 `listActivity` 响应 |
| `get-info.data.json` | `GET /rjyHd/getInfo/<活动ID>` 返回的 `data`（49 字段） | 2026-11-03，同上第三十一节 |
| `get-join-info.json` | `POST /rjyHdCyr/getJoinInfo/<活动ID>`：未报名与已报名两种 | 2026-11-03，同上第三十四节 |
| `signup-replies.json` | `GET /rjyHdCyr/signUp/<hash>` 的业务回包分类 | 2026-11-02～03，同上第十四、二十八、三十九、四十节；规则见架构修订设计 3.3 |
| `second-classroom-report.json` | `POST /dr/api/rjySjcj/detail` 返回的 `data`（二课成绩单：分类得分、分类结果、总评） | 2026-11-29，本次运行观测（已登录学生端会话打开二课成绩单） |
| `second-classroom-score-items.json` | `POST /dr/api/rjySjcj/listScoreSituation` 返回的 `data`（加分/减分明细） | 2026-11-29，同上（素质画像页） |
| `term-list.json` | `POST /dr/api/upms/term/select/list` 返回的学期数组 | 2026-11-29，同上 |
| `schedule-week.json` | 学校课表服务按学号与周次查一周（GET，不带登录凭据；地址与路径不入库） | 2026-12-14，用户提供的脱敏回包与字段口径（决策 023） |
| `my-activity-list.json` | `POST /dr/api/rjyHdCyr/listMyActivity` 返回的 `data`（我的活动与得分，分页） | 2026-11-30 真实回包确认外壳与 7 个字段；待认定形状待补 |

### 原始 vs 映射后

`listActivity` 的条目有两层形态，两份都留，不要只留一份：

| 形态 | 文件 | 字段名 | 用途 |
|---|---|---|---|
| 学校原样 | `list-activity.raw-item.json` | `bmkssj`、`bmjssj`、`hdkssj`、`hdjssj`、`hdmc`、`hddd`、`hdlx`、`bmzt`、`cyrId`、`hbzj`、`id` | 验「学校真这么返回时，映射还对得上」；学校改字段名时这里先红 |
| 程序映射后 | `list-activity.items.json` | `sign_start`、`sign_end`、`act_start`、`act_end`、`name`、`place`、`type`、`signed` 等 18 个 | 验下游（计划、界面、测试替身）读到的形状 |

映射在 `local/grab.py` 的 `fetch_activities()`：
`bmkssj → sign_start`、`bmjssj → sign_end`、`hdkssj → act_start`、`hdjssj → act_end`、
`hdmc → name`、`hddd → place`、`hdlx → type`、`bmzt == 1 → signed`。

响应外壳（2026-11-04 实测）：
`{"code": 1, "message": "操作成功！", "data": {"count": N, "list": [...]}, "version": "1.0"}`。
`code=1` 成功；`code=4001` 登录失效；`code=0` 是业务拒绝（例：「账号或密码错误！」）。

`cyrId`、`hbzj` 程序目前没用到，但学校会返回，样例里保留形状。

## 取消接口与 get-info 的映射（2026-11-07，决策 016）

- `GET /dr/api/rjyHdCyr/cancel/<id>`（明文 id，无请求体）**没有实测回包样例**，本目录不提供它的形状。
  工具把回包只当参考：取消成功与否一律以 `getJoinInfo` 复查为准（复查为未报名才算取消）。
  回包里的 `message` 只在复查仍为已报名时作为学校原话显示，不写进运行记录。
- `get-info.data.json` 的两个键按三态映射（`local/grab.py` 的 `parse_attendance_detail`，值为 1 真、0 假，缺失或认不出为 null）：
  - `qxbm` → `cancel_allowed`：取消的前置条件之一，须为真才调取消接口。
  - `sfkybm` → `can_sign`：只映射，界面不展示，不作为冲突依据（学校不写冲突原因，见学校前端分析 9.4）。
- 未报名判定（`_join_state`）沿用原规则：`getJoinInfo` 的 `data` 为 null、`sfcx` 为 1、或 `sfbm` 明确为假，即未报名；其余按已报名（见 `get-join-info.json`）。

## 第二课堂成绩单（2026-11-29）

查询顺序（学生端实测）：

1. `POST /dr/api/upms/term/select/list`，无请求体 → `data` 是学期数组，取 `defFlag=1` 的 `year` / `termName`。
2. `POST /dr/api/rjySjcj/detail`，请求体 `{"xn":"2026-2027","xq":"第一学期","xh":"<学号>"}` → 单学期成绩单。
   `xh` 是学号，来自已登录信息（`/dr/api/auth/info` 的 `data.xh` 或本机 `session.json` 的 `student_no`），
   **不要写进日志、不要推给飞书**。
3. `POST /dr/api/rjySjcj/listScoreSituation`，请求体 `{"xn":"2026-2027","xq":"第一学期"}` → 加减分明细。

成绩单 `data` 的字段含义：

| 字段 | 含义 | 说明 |
|---|---|---|
| `sxcz` / `sxczJg` | 思想成长 得分 / 结果 | `*Jg` 为 `"合格"` 或 null |
| `sjxx` / `sjxxJg` | 实践学习 | |
| `jycy` / `jycyJg` | 就业创业 | |
| `sswh` / `sswhJg` | 宿舍文化 | |
| `ydjk` / `ydjkJg` | 运动健康 | |
| `jshj` / `jshjJg` | 竞赛获奖 | |
| `zttg` / `zttgJg` | 主题投稿 | |
| `xqzj` / `xqzjJg` | 学期总结 | |
| `ljjf` | 累计减分 | 页面结果显示为「——」 |
| `zf` | 实践学分（总分） | 字符串，可能带一位小数 |
| `jg` | 总评 | `"合格"` 或 null |

判定口径（实测）：

- 分类结果由学校算好返回；`*Jg` 为 null 或缺失时，学生端模板按「不合格」显示（`sxczJg || "不合格"`）。
- 总评 `jg` 同理，null 或缺失按「不合格」显示。
- **60 分线、各分类最低分都没有出现在回包里**，是服务端规则；要显示「还差多少分」只能由用户提供阈值，不能从接口反推。
- 回包里没有奖学金资格字段；「能领奖学金」不能由这个接口直接判定。
- 样例里的分数、事项名、姓名、班级、公司均已替换；`xh` 用 10 位假值。

## 我的活动与得分（2026-11-30 补样例）

- 请求：`POST /dr/api/rjyHdCyr/listMyActivity`，请求体
  `{"hdmc":"","pageNum":1,"pageSize":8,"rdzt":null,"xn":"2026-2027","xq":"第一学期"}`。
  `hdmc` 是活动名搜索词；`rdzt` 是认定状态筛选（`null` 不筛、`0` 待认定、`1` 已认定、`2` 不认定）；
  `xn` / `xq` 取自 `term-list.json` 的当前学期。
- 回包外层已由 2026-11-30 的真实回包确认，与成绩单三件套同一条 `/dr/api` 外壳：
  `{"code":1,"message":"操作成功！","data":{"count":N,"list":[...]},"version":"1.0"}`。
  `count` 是总条数（本次 24），`list` 是当前页；学生端一页取 8 条。
- 列表项正好这 7 个字段（2026-11-30 真实回包确认）：
  `id`、`cyrId`、`hdlx`、`hdmc`、`hdkssj`、`hdjssj`、`sjdf`。
  `hdlx` 是活动类型，`hdkssj` / `hdjssj` 是活动开始与结束时间；
  `sjdf` 是学校认定的实际得分，**字符串**——真实回包出现 `"0"` 这种整数形态，
  不能按数值类型读，也不能假设一定带一位小数。
- **还没认定**：本次真实回包没有覆盖待认定记录，样例里 `sjdf` 为 `null` 是草案；
  要按 `rdzt=0` 再抓一次才能定形状。`sjdf` 为 `"0"` 时应显示 0 分，
  不能把 `"0"` 直接当「还没认定」。`rdzt` 只出现在请求筛选中，
  列表项字段里没有它（2026-11-30 回包确认）。
- **证据边界**：2026-11-29 的盘点只记录了字段名；2026-11-30 的真实回包确认了分页外壳、
  7 个字段与 `sjdf` 的字符串形态。待认定形状与空页样例仍待实测替换。
- 脱敏：抓到的原始回包未入库；活动名写 `<文本>`，`id` 与 `cyrId` 用 32 位明显假值，
  时间保留真实形状；不带姓名、学号、班级与公司。

## 脱敏规则

- **文本类**（活动名、地点、组织单位、简介、院系名等）→ `<文本>`；
- **身份类**（人名、工号、创建者姓名/工号、账号、经纬度）→ `<已遮>`；
- **id**：32 位明显假值（`00000000000000000000000000000000` / `111...`），不保留任何真实 id 片段；
- **状态字段**（`signed`、`sfbm`、`qddkfw`、`fbzt`、`state` 之类）与**时间字段**
  （报名窗口、活动时段、签到/签退窗口）保留真实取值形状，时间用真实日期；
- **一律不出现**：运行时密钥、token、hash、请求头、cookie、账号密码、真实站点地址与学校名。

## 学校改接口时怎么更新

1. 用已授权的方式按同一路径重新取一次真实回包（只取字段名与类型，不抄个人信息）；
2. 按上面的规则脱敏，替换对应文件；
3. 在本文件表格里补一行日期与 `live-check` 节号（没有新证据就写「本次运行观测」）；
4. 字段增删、改名或类型变化，在上面的表格下再加一行说明「改了哪个字段、哪次日期」——
   两份测试都以本目录为准，改了这里就等于改契约。
