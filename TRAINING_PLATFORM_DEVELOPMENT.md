# 交易练习平台开发文档

## 1. 产品目标

在现有 A 股短线研究工作台中补齐“训练闭环”：用户可以选择历史交易日和标的，在历史行情回放中进行模拟买卖，系统自动沉淀训练记录、订单、成交、权益曲线和复盘笔记，并给出胜率、盈亏比、回撤、纪律执行等统计。

平台定位不是券商交易终端，而是短线研究者的刻意练习工具。核心价值是把“看图复盘”变成“下单练习 + 交易记录 + 结果归因 + 规则修正”。

## 2. 目标用户与场景

- A 股短线交易练习者：训练打板、低吸、突破、回踩、龙头切换等模式。
- 策略研究者：验证候选池策略在不同市场情绪下的可执行性。
- 复盘用户：回看历史走势时记录交易理由、情绪、错误类型和改进动作。

典型流程：

1. 选择训练日期、股票代码、初始资金和训练模式。
2. 系统返回该标的历史 K 线序列和回放控制状态。
3. 用户在任意回放时间点提交模拟买入/卖出。
4. 系统按当前回放价格生成成交，更新持仓、现金和账户权益。
5. 用户结束训练，填写复盘笔记和标签。
6. 系统生成训练统计：收益率、最大回撤、胜率、盈亏比、交易次数、纪律问题。

## 3. 功能待办列表

### M1 训练基础闭环

- [x] 新增训练会话数据模型：训练日期、代码、初始资金、现金、状态、模式、回放位置。
- [x] 新增模拟订单/成交数据模型：方向、数量、价格、手续费、时间点、订单状态。
- [x] 新增训练事件和复盘笔记数据模型：标签、纪律、情绪、总结。
- [x] 新增训练统计模型：收益率、最大回撤、交易次数、胜率、盈亏比。
- [x] 新增 Alembic 迁移。
- [x] 新增训练 API：创建会话、查询会话、行情回放、推进回放、下单、结束会话、统计列表。
- [x] 新增前端训练页面：回放控制、K 线表格、账户面板、下单面板、成交记录、复盘笔记。
- [x] 新增后端测试并通过现有测试。

### M2 复盘增强

- [x] 支持训练标签管理：打板、低吸、突破、回踩、追涨、止损、空仓等待。
- [x] 支持错误类型记录：冲动交易、未按计划、过早卖出、过晚止损、仓位过重。
- [x] 支持训练统计列表：展示收益率、胜率、回撤、交易次数。
- [x] 支持训练列表筛选：代码、日期、模式、收益区间、标签。
- [x] 支持权益曲线序列化返回，用于前端图表。
- [x] 支持每笔交易 R 倍数和持仓周期统计。

### M3 回放体验

- [x] 支持多周期切换：日线、60 分钟、15 分钟、5 分钟。
- [x] 支持播放步进：后退、前进、快进 5、快进 20。
- [x] 支持双盲训练：前端隐藏代码、名称和真实日期。
- [x] 支持训练中隐藏未来 K 线，只显示当前回放位置之前的数据。
- [x] 支持快捷键：买入、卖出、前进、后退。

### M4 数据与策略联动

- [x] 支持从候选池一键开始训练。
- [x] 支持按策略类型生成训练集。
- [x] 支持训练结果回写到候选表现统计。
- [x] 支持市场情绪、板块强度与训练结果关联分析。

### M5 AI 辅助复盘

- [x] 自动总结训练问题。
- [x] 识别重复错误模式。
- [x] 基于历史训练表现生成下一轮训练计划。
- [x] 为每个 setup 输出执行质量评分。

## 4. 数据模型设计

### training_sessions

训练会话主表。

- id：主键
- security_code/security_name：训练标的
- trade_date：训练交易日
- mode：replay / blind / live_paper
- status：active / finished / archived
- initial_cash：初始资金
- cash：当前现金
- position_qty：当前持仓数量
- avg_cost：持仓均价
- realized_pnl：已实现盈亏
- current_bar_index：当前回放位置
- started_at/finished_at：开始和结束时间
- review_notes：复盘总结
- tags_json：标签数组
- discipline_score：纪律评分

### paper_orders

模拟订单表。

- id：主键
- session_id：训练会话
- side：buy / sell
- quantity：数量
- order_type：market / limit
- limit_price：限价
- status：filled / rejected
- bar_index：下单时的回放位置
- submitted_at：提交时间
- reason：交易理由

### paper_fills

模拟成交表。

- id：主键
- order_id/session_id：订单与会话
- side：方向
- quantity：成交数量
- price：成交价格
- fee：手续费
- filled_at：成交时间
- pnl：卖出成交对应已实现盈亏

### training_journal_entries

训练日志表。

- id：主键
- session_id：训练会话
- bar_index：记录时的回放位置
- entry_type：plan / emotion / mistake / review
- content：内容
- tags_json：标签
- created_at：创建时间

## 5. API 设计

- `POST /api/v1/training/sessions`：创建训练会话。
- `GET /api/v1/training/sessions`：查询训练会话列表。
- `GET /api/v1/training/sessions/{id}`：查询训练会话详情。
- `GET /api/v1/training/sessions/{id}/replay`：返回当前可见历史 K 线和当前价格。
- `POST /api/v1/training/sessions/{id}/step`：推进或回退回放位置。
- `POST /api/v1/training/sessions/{id}/orders`：提交模拟订单。
- `POST /api/v1/training/sessions/{id}/journal`：写入训练日志。
- `POST /api/v1/training/sessions/{id}/finish`：结束训练并生成统计。
- `GET /api/v1/training/stats`：查询训练统计汇总。
- `GET /api/v1/training/sessions/{id}/equity-curve`：查询权益曲线。
- `GET /api/v1/training/sessions/{id}/trade-metrics`：查询交易级 R 倍数和持仓统计。
- `GET /api/v1/training/sessions/{id}/ai-review`：查询自动复盘诊断。
- `POST /api/v1/training/sessions/from-candidates`：按候选池批量创建训练集。
- `POST /api/v1/training/sessions/{id}/writeback-candidate`：将训练收益回写候选表现。
- `GET /api/v1/training/sessions/{id}/market-attribution`：查询市场情绪与板块强度归因。

## 6. 前端页面设计

新增“训练”一级页面，采用工作台布局：

- 顶部：训练参数、开始训练、训练状态。
- 左侧主体：历史 K 线回放表、当前价格、回放控制。
- 右侧账户面板：现金、持仓、均价、浮动盈亏、总权益。
- 下单面板：买入/卖出、数量、理由。
- 底部：成交记录、训练日志、复盘总结、统计结果。

## 7. 验收标准

- 用户可以从前端创建训练会话。
- 用户可以推进历史行情回放。
- 用户可以提交买入和卖出，系统自动生成成交。
- 系统正确更新现金、持仓、均价、已实现盈亏和权益。
- 用户可以结束训练并看到收益率、最大回撤、交易次数、胜率和盈亏比。
- 后端测试、前端构建通过。

## 8. 当前实现状态

本轮开发完成 M1 基础闭环，补齐 M2 的筛选、权益曲线、交易级统计，完成 M3 的多周期切换、盲训和快捷键，完成 M4 的候选入口、策略训练集生成、候选表现回写和市场/板块归因，并提供 M5 的本地启发式 AI 复盘。
