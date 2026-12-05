# POLYMACRO // 全球宏观情报与预测市场套利终端 (MVP)

一个面向宏观与事件驱动研究者的实时新闻情报与定价错价观察网站（Next.js + Python 采集与量化引擎）。

首页打开即展示当前快照的全部快讯，合并欧美财经、中国政策和特朗普公开动态。事件按市场冲击分排序，同分时按发布时间排序。

## 数据与量化模块

1. **预测市场 vs 实际市场定价 · 套利与错价雷达**
   - **利率与宏观期货**：Polymarket 美联储议息合约 vs Kalshi 同场次跨所直比 + CME 30D 联邦基金利率期货 (`ZQ`) 隐含路径 + 美债 `10Y-3M` 收益率曲线
   - **跨预测市场 & 加密衍生品**：Polymarket BTC 价格/触达合约 vs Deribit 实时期权曲面（Black-Scholes `N(d2)` 到期概率与首达障碍概率）
   - **外汇与大宗商品**：地缘/能源预测市场概率 vs WTI 原油 (`CL=F`) / COMEX 黄金 (`GC=F`)，以及特朗普/媒体关税密度 vs `USD/CNY` & `DXY`
   - **股市与行业 ETF**：中国政策密集度 vs `KWEB`/`FXI` 相对标普 500 超额收益，以及科技预测市场 vs `SOXX`/`NDX`
   - 内置 **套利期望收益 & 半凯利仓位测算器**
2. **特朗普动态监控 (X / Truth Social)**：实时抓取 Truth Social 原文镜像 + X/政策新闻快讯（支持通过环境变量 `X_BEARER_TOKEN` 直连 X API v2），自动打标并关联受冲击资产实时涨跌幅
3. **Polymarket 热门宏观定价**：接入 Polymarket 官方 Gamma API，按 24h 成交量聚合宏观/政治/地缘/金融/加密热门盘口（自动过滤电竞与体育噪音）
4. **中国重大政策雷达**：直连中国政府网官方 JSON (`gov.cn/pushinfo`) + 发改委/央行/财政部/证监会/新华社受权发布聚合，联动 `USD/CNY`、`KWEB`、`FXI`、`ASHR`、`^HSI`
5. **欧美主流财经快讯**：聚合 Financial Times、Bloomberg、The Information、Reuters 公开 RSS，支持按媒体/关键词检索并一键跳转原文

## 快速运行

```powershell
# 仅刷新实时数据快照
powershell -ExecutionPolicy Bypass -File D:\macro-arb-terminal\refresh.ps1

# 刷新数据并启动本地网站 (http://localhost:3100)
powershell -ExecutionPolicy Bypass -File D:\macro-arb-terminal\start.ps1

# 使用现有快照生成两本本机模拟账簿
python collector/shadow_engine.py --rebalance
python collector/ratesfx_engine.py --rebalance
```

## 快速上线部署（Render Blueprint 一键部署）

本仓库已内置多阶段 `Dockerfile`（Node.js 22 + Python 3 零依赖采集）和 `render.yaml` 蓝图，并包含：
- **全局 3 分钟手动刷新冷却防刷 + 并发锁**（防止访客频繁点击触发上游限流）
- **后台每 10 分钟自动定时采集**（访客随时打开即可看到最新全中文数据）
- **健康检查端点** `/api/health`

一键部署到 Render：
1. 打开 https://render.com/deploy?repo=https://github.com/hellozip/polymacro-terminal
2. 登录 Render（连接 GitHub），点击 **Apply** 创建 Web Service（默认 Free 套餐，后续如需要常驻不休眠可升级 Starter）
3. 等待约 2~3 分钟构建完成，即可获得公开 HTTPS 网址（`https://polymacro-terminal.onrender.com` 或 Render 分配域名）直接分享给他人访问！

## 扩展付费数据源（可选）

在启动前设置环境变量即可无缝接管：
- `X_BEARER_TOKEN`：配置 X API v2 Bearer Token 后，`collector/collect.py` 将自动直拉 `@realDonaldTrump` 官方 X 推文。
