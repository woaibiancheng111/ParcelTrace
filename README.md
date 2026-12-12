# ParcelTrace｜仓配履约异常调查台

## 导出并离线复核调查

完成调查后，页面可下载 JSON 证据包，包含冻结快照、结论、证据引用、审批状态、工单和审计记录。也可访问 `GET /api/cases/{id}/evidence`；未调查返回 409。复核前先安装 `requirements.txt`，无需启动服务、数据库或模型：

```sh
python -m parcel.evidence PT-61021-evidence.json
```

命令检查 SHA256，并用相同业务策略离线重算结论与证据引用；内容被修改或结果与策略不一致时退出 1。摘要用于检测内容损坏，不是数字签名，不能证明源端或复核人身份，也不能防止他人重写整份快照。审批后的审计记录通过相同下载入口获得。

## v1.1：先对账，再调查

**新版入口不是旧的 8766 页面。** Windows 双击 `lab.cmd`，打开 http://127.0.0.1:8767/lab.html 。它启动独立承运模拟服务（8768）与调查台（8767），数据库为 var/reconciliation.sqlite，不覆盖旧演示。真实模型模式：已安装 Ollama 和 qwen2.5:0.5b 时，运行 `.\lab.cmd --model`。Linux/macOS 安装 requirements.txt 后可用 `python lab.py`。本地演示，无身份认证，不要对公网开放。

先接收批次，观察为什么拿到 #12 仍只有 7/12；再尝试补取损坏的 #3–4，看系统是否会错误发布。数据齐全后，才允许判断哪一票确实没有承运扫描。**[新版演示与简历稿](docs/v1.1-interview.md)** 包含可复现命令、真模型错误样例与设计取舍。

[批次对账台截图](docs/reconciliation.png) · [恢复演练报告](docs/recovery-drill.json) · [100 个传输扰动实验](docs/reconcile-sweep.json)

以下为原有单票调查台与 v1.0 评测，和上面的批次对账实验分开统计。


同一票货，仓库在 12:00 记录了交接，18:00 还看不到揽收。是承运商漏扫，还是轨迹接口只同步到了 10:00？两种情况的页面都可能显示“暂无物流”，但不能派同一张工单。

ParcelTrace 面向这个问题：让 Agent 选择只读调查工具，用事件时间和同步水位校验结论，必要时拒判；建议和审批分离。数据均为合成快照。**这是单机研究与面试演示项目，不是生产 WMS，不会触达真实物流系统。**

![调查工作台](docs/workbench.png)

## Windows 快速运行

需要 Python 3.12（首次安装依赖需要网络）。进入项目目录：
- 普通演示：双击 `start.cmd`，打开 http://127.0.0.1:8766 。离线策略不调用模型。
- 真模型：安装并运行 Ollama，执行 `ollama pull qwen2.5:0.5b` 后运行 `.\start.cmd model`。此次本机已准备模型。端口被占用说明已有服务，先打开页面。不要同时启动两个实例。
- 其他支持 JSON Schema 的 OpenAI 兼容服务：设置 `PARCEL_MODEL_URL`（以 /v1 结尾）、`PARCEL_MODEL_NAME`，需要时设置 `PARCEL_MODEL_KEY`；运行普通启动脚本。不要把密钥写进 Git。额度或格式错误会降级；调查轨迹标明 model / policy / fallback。
- 换成新演示数据：启动前设置 `$env:PARCEL_DB="$PWD/var/interview-02.sqlite"`。不需要删除旧数据库。已调查快照不会因更换模型而重新运行。
- Linux/macOS：`python3 -m venv .venv`，激活，`python -m pip install -r requirements.txt`，`python run.py`。接口索引：`/docs`，健康探针：`/health`。

## 90 秒演示

1. 选择 **PT-61024 杭州临平 → 南京江宁**，运行调查。交接已过去七小时，承运数据却晚八小时。结果是“证据不足”，不是“丢件”。点击 wm:carrier 回到数据水位。
2. 展开“假设回放”，选“只让承运数据水位追平”。没有新增扫描，但结论变为“交接后未揽收”。改选“补收揽收扫描”，结果变成“正常履约”。这里的假设并不是声称业务真实发生了变化；退出回放，原结论不变。
3. 打开 **PT-61021 余杭良渚 → 上海青浦**，查看调查轨迹和引用。复核人填写意见并批准，生成一张本地工单；刷新后仍存在。也可驳回。想重演：用上面的新数据库，或导入 [示例快照](examples/incomplete-feed.json)，更换 id 可作为新快照。

## 架构和取舍

浏览器 → FastAPI → 不可变快照（SQLite WAL）→ 有限工具循环 → 策略验证器 → 待复核报告 → 人工审批事务 → 工单与审计。

| 层 | 位置 | 关键约束 |
| --- | --- | --- |
| 数据契约 | parcel/model.py | 时区必填，拒绝未来事件；按事件时间排序，同 ID 同内容去重、冲突返回 422。水位表示该时刻及以前已齐，不等同于最后一条扫描。|
| 调查 Agent | parcel/agent.py | 根据已观察结果选择 carrier / warehouse / coverage；最多三次，不重复读。多条可行分支时由模型选择；单选直接执行。模型只接收时间和裁剪观察，不接收运单编号、站点、审批意见。|
| 结论验证 | 同上 judge | 签收可提前终止；判断“缺失”须有同步水位；4h 的交接未揽收、24h 的运输停滞、到截止未交接是本项目定义的策略，不是行业标准。每个结论引用已读取证据。|
| 假设回放 | parcel/replay.py | 克隆快照、修改指定条件、离线重算，不调用远端模型、不持有数据库写句柄。|
| 并发与审计 | parcel/db.py | 调查时不在模型调用期间占写锁。竞争调查可能重复计算，但只保存首份报告。审批用 BEGIN IMMEDIATE、状态和版本检查、工单唯一约束，同一事务写工单与审计，陈旧请求返回 409。|
| 前端 | web/ | 原生 JS，同源部署。队列搜索、JSON 导入、证据锚点、回放、审批和移动端均不依赖前端构建链。|

**为什么不用大模型直接判责？** 合成快照能证明“到某一时刻还没有扫描”，不能证明货物丢失或某方有责。工具选择有弹性，业务结论和副作用应当可重复、可复核。这个项目是受限工作流 Agent，不是通用自主代理；没有训练或微调模型，也没有必要为结构化事件加向量库。

## 测试和指标复现

在项目根目录、已激活的虚拟环境中运行：

~~~sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -v
python -m eval.run
python -m pip install playwright==1.56.0
python -m playwright install chromium
python scripts/browser_check.py
~~~

本机使用已安装 Chrome，设置 `$env:PARCEL_BROWSER_CHANNEL="chrome"` 可跳过下载浏览器。浏览器测试启动独立服务和临时数据库，不改动演示记录。

- 自动化测试含 6 路并发调查、8 路并发审批（1 成功，7 个 409）、超时和非法工具降级、不可变回放、持久化、分片对账和证据包离线复核。当前数量以测试命令输出为准。
- [离线评测](docs/eval-result.json)：16 个手写场景 × 原始、逆序、重复投递、时间平移 = 64 个输入；部分变体等价，**不是 64 个独立样本**。结论和金标证据集合分别为 64/64。消融仅修改水位为“总是齐全”，其他策略不变，结论匹配降至 48/64；16 个变体把未知误判为异常。不可外推为生产准确率。
- [模型实测](docs/model-smoke.json)：本机 Ollama / qwen2.5:0.5b 在 7 个示例中均选用过真实模型分支，无降级。这是接入冒烟，不是模型能力排行榜。设置模型环境变量后运行 `python -m scripts.model_smoke` 可重新检查。
- [桌面截图](docs/workbench.png) / [移动截图](docs/mobile.png)：Chrome 完成调查、回放、审批、刷新持久化、移动端搜索与拒判。无生产流量或性能 SLA 声明。

## 发布与部署

[GitHub Actions](.github/workflows/verify-release.yml) 在 push/PR 上跑 Windows/Linux 契约测试与评测、浏览器测试、容器健康检查。推送 v 前缀标签且所有检查通过后，生成源码 ZIP、SHA256 并发布 GitHub Release。远程执行状态以 Actions 记录为准。本地打包：`python scripts/package.py v1.0.0`。脚本只从提交归档，不含数据库、环境变量或虚拟环境。

容器路径（本机 Docker daemon 未运行，未本地验证）：`docker build -t parceltrace .`，`docker run --rm -p 127.0.0.1:8766:8766 -v parceltrace-data:/app/var parceltrace`。无租户隔离或用户认证，复核人是演示用文本字段；不要直接暴露公网。

## 尚未解决的问题

真实业务需要鉴权、租户隔离、真实上游完整性协议和工单幂等投递；本项目不猜测上游水位。相同事件时间的承运扫描按 ID 稳定排序，不代表已恢复真实因果；多包裹拆合单、签收撤销、跨时区营业日历未建模。SQLite 适用于本地演示，不代表分布式吞吐能力。

[简历与面试稿](docs/resume.md)
