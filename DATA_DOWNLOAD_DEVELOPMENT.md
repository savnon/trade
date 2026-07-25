# 数据下载模块开发文档

## 1. 目标

为交易练习和策略复盘补齐本地数据下载能力。用户可以默认下载最近一年数据，也可以按自定义时间区间、股票代码和周期下载；系统需要支持增量下载、断点续传、任务状态监控、覆盖率查看和后续真实数据源扩展。

## 2. 参考项目结论

参考项目：
- `C:\workspace\TradingAgents-CN`
- `C:\workspace\daily_stock_analysis`
- `C:\workspace\jin-ce-zhi-suan`

可复用思想：
- `daily_stock_analysis` 的 AkShare/efinance 数据源组合、超时控制、缓存和降级策略适合后续真实源接入。
- `jin-ce-zhi-suan` 的 Tushare/TDX、本地缓存、增量同步和检查点恢复思路适合下载任务化。
- 当前项目已有 `Provider` 抽象和 `IngestService`，本轮优先把下载流程、任务状态、增量和断点机制做完整；同时接入 AkShare 作为可选真实数据源。

## 3. 功能代办列表

- [x] 新增下载任务模型 `data_download_tasks`。
- [x] 新增任务状态：等待、运行中、暂停、成功、失败、取消。
- [x] 新增数据类型：证券列表、交易日历、K线行情、市场快照、全部。
- [x] 支持默认最近一年下载。
- [x] 支持自定义开始日期和结束日期。
- [x] 支持按股票代码列表下载，留空时使用已知股票池。
- [x] 支持周期参数：`daily`、`60m`、`15m`、`5m`。
- [x] 支持增量下载：已有 K 线按最后一根 bar 的下一天继续。
- [x] 支持强制刷新：忽略增量起点，按完整区间重拉并 upsert。
- [x] 支持断点续传：任务 checkpoint 保存已完成代码或日期。
- [x] 支持任务状态监控：总项、完成项、当前项、总行数、写入行、跳过行、失败项、速度。
- [x] 支持恢复任务接口。
- [x] 支持数据覆盖率接口：代码、名称、周期、首条时间、末条时间、行数。
- [x] 新增 AkShare 可选 Provider：证券列表、交易日历、K线行情、市场快照。
- [x] 新增前端数据下载页面。
- [x] 新增专项后端测试。

## 4. 后端设计

### 数据模型

`data_download_tasks`
- `name`：任务名称
- `provider_name`：数据源名称，当前可用 `akshare`
- `data_kind`：下载数据类型
- `period`：K线周期
- `start_date/end_date`：下载区间
- `incremental`：是否增量下载
- `resume_enabled`：是否启用断点续传
- `force_refresh`：是否强制刷新
- `status`：任务状态
- `total_items/completed_items/current_item`：进度监控
- `total_rows/upserted_rows/skipped_rows/failed_items`：传输统计
- `checkpoint_json`：断点状态
- `errors_json`：错误列表
- `options_json`：扩展选项，当前保存代码列表

### 服务层

核心文件：`services/api/src/trade_workbench/services/data_download.py`

主要流程：
1. `create_task` 规范化日期区间，最近一年默认从结束日向前推 365 天。
2. `run_task` 根据数据类型顺序调用证券、日历、K线和快照下载。
3. `_download_bars` 按代码下载 K 线，并把完成代码写入 checkpoint。
4. `_incremental_start` 根据 `bars` 表现有最后时间决定增量起点。
5. `_download_snapshots` 按日期下载市场快照，并把完成日期写入 checkpoint。
6. `coverage` 汇总本地 K 线覆盖范围。

### API

- `POST /api/v1/downloads/tasks`：创建并执行下载任务。
- `POST /api/v1/downloads/tasks/{task_id}/resume`：从 checkpoint 恢复任务。
- `GET /api/v1/downloads/tasks`：查询任务列表。
- `GET /api/v1/downloads/tasks/{task_id}`：查询任务详情。
- `GET /api/v1/downloads/coverage`：查询本地数据覆盖率。

## 5. 前端设计

页面：`/downloads`

组件文件：`apps/web/src/pages/DataDownload.tsx`

功能：
- 创建下载任务表单：数据源、数据类型、周期、最近一年、自定义区间、股票代码、增量、断点续传、强制刷新。
- 传输状态监控：当前任务、进度条、当前项、行数、写入、跳过、失败、速度。
- 任务列表：任务状态、区间、进度、更新时间、续传操作。
- 覆盖率列表：每只股票的首条、末条和行数。
- 自动刷新：每 5 秒刷新任务和覆盖率。

## 6. 真实数据源接入计划

当前 `ProviderFactory` 已支持：
- `akshare`：真实 A 股数据源，需要安装可选依赖。

优先级建议：
1. efinance：作为行情和基础信息降级源。
2. Tushare：作为可配置 token 的高质量历史数据源。
3. TDX：作为本地或网络行情补充源。

AkShare 使用方式：
- 安装依赖：`pip install akshare pandas`
- 或安装 API 可选依赖：`pip install -e "services/api[real-data]"`
- 前端 `/downloads` 页面选择数据源 `akshare`。
- 后端接口 `provider_name` 传 `akshare`。

接入要求：
- 每个真实源实现统一 `Provider` 接口。
- 网络请求需要超时、重试和限速。
- 写入仍统一走 `IngestService`，保持 upsert 和统计逻辑一致。
- 源级缓存可放在 provider 内部，不直接绕过领域模型。
- 数据源失败时应记录到任务 `errors_json`，不让整个应用崩溃。

## 7. 验收结果

已通过：
- `python -m ruff check` 下载相关后端文件
- `python -m pytest services/api/tests/test_downloads.py -q`
- `npm run lint:web`
- `npm run build:web`

后续完整验收使用：
- `npm run check`
- 访问 `http://127.0.0.1:5173/downloads`
