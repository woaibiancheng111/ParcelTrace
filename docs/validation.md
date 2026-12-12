# 验证与指标复现

在项目根目录、已激活的虚拟环境中运行：

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -v
python -m eval.run
```

测试覆盖快照契约、超时和非法工具降级、并发调查、并发审批、不可变回放、持久化、分片对账与证据包。证据包测试包括合法批准、驳回、免审批，以及重新计算摘要后的状态、版本、工单和审计篡改。测试数量以命令输出为准。

## 浏览器与恢复演练

```sh
python -m pip install playwright==1.56.0
python -m playwright install chromium
python scripts/browser_check.py
```

也可设置 `PARCEL_BROWSER_CHANNEL=chrome` 使用已安装的 Chrome。浏览器检查启动独立服务和临时数据库，不改动演示记录。

批次对账的恢复步骤和命令见[批次对账演示](v1.1-interview.md)。已有结果为[恢复演练报告](recovery-drill.json)和[传输扰动实验](reconcile-sweep.json)。这些文件是已记录的实验，不表示每次提交都重新执行。

## 指标含义

[离线评测结果](eval-result.json)包含 16 个手写场景，每个生成原始、逆序、重复投递和时间平移变体，共 64 个输入。部分变体等价，不是 64 个独立样本。记录中结论和金标证据集合均为 64/64。

消融只将水位改为“总是齐全”，其他策略不变。记录中结论匹配为 48/64，16 个变体将未知误判为异常。该结果不代表生产准确率。

[模型冒烟记录](model-smoke.json)记录 Ollama 和 `qwen2.5:0.5b` 的七个示例。它验证真实模型分支接入，不用于比较模型能力。配置模型后运行 `python -m scripts.model_smoke` 可生成新记录。

## 自动检查

[GitHub Actions](../.github/workflows/verify-release.yml)配置 Windows 和 Linux 契约测试、离线评测、浏览器检查与容器健康检查。标签发布流程生成源码 ZIP 和 SHA256。托管执行结果以对应 Actions 记录为准。
