# ParcelTrace｜仓配履约异常调查台

ParcelTrace 用合成物流快照演示一条可复核的调查流程：先确认上游数据是否齐全，再调查履约异常，最后由人工决定是否生成工单。

同一票货在交接后没有揽收记录，可能是承运商漏扫，也可能是轨迹接口尚未同步。Agent 选择只读工具，策略校验器结合事件时间和同步水位判断是否有足够证据。页面支持假设回放、审批和证据包下载。

![调查工作台](docs/workbench.png)

## 启动单票调查台

需要 Python 3.12。Windows 在项目根目录运行：

```powershell
./start.cmd
```

脚本创建虚拟环境并安装依赖。打开 <http://127.0.0.1:8766>。默认使用离线策略，不需要模型或 API key。

Linux 和 macOS 在项目根目录运行：

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py
```

API 文档在 `/docs`，健康探针在 `/health`。数据保存在本地 SQLite。模型配置和新建演示数据库的方法见[运行指南](docs/running.md)。

## 演示调查与审批

1. 选择 **PT-61024 杭州临平 → 南京江宁**，运行调查。承运数据水位落后，结论为“证据不足”。点击 `wm:carrier` 查看原因。
2. 展开假设回放，选择“只让承运数据水位追平”。没有新增扫描，但结论变为“交接后未揽收”。选择“补收揽收扫描”后，结论变为“正常履约”。退出回放，原快照和报告不变。
3. 选择 **PT-61021 余杭良渚 → 上海青浦**，运行调查并批准。页面生成一张本地工单，刷新后仍存在。下载 JSON 证据包。
4. 在已安装依赖的项目根目录离线复核下载文件：

```sh
python -m parcel.evidence PT-61021-evidence.json
```

复核检查摘要、策略结论、证据引用和审批流程的一致性。状态、版本、工单或审计被改成互相矛盾的值时，即使重新计算摘要也会失败。格式、退出码和校验边界见[证据包参考](docs/evidence.md)。

## 演示批次对账

Windows 运行 `./lab.cmd`，Linux 和 macOS 运行 `python lab.py`。打开 <http://127.0.0.1:8767/lab.html>。

这个入口启动调查台和独立承运模拟服务，使用 `var/reconciliation.sqlite`。先接收批次，再补取缺失分片。系统拒收损坏分片，只有数据齐全后才发布可调查的快照。步骤见[批次对账演示与面试稿](docs/v1.1-interview.md)。

## 文档

- [运行指南](docs/running.md)：模型配置、独立数据库、容器和源码打包。
- [架构与业务约束](docs/architecture.md)：工具选择、同步水位、审批事务和当前限制。
- [证据包参考](docs/evidence.md)：离线复核命令与状态校验规则。
- [验证与指标复现](docs/validation.md)：测试命令、离线评测和证据文件。
- [简历与面试稿](docs/resume.md)：与项目验证对应的表述。

项目使用合成数据，没有用户认证、租户隔离或真实物流写接口。复核人是演示文本字段，适合本地演示。
