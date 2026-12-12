# 证据包参考

完成调查后，页面和 `GET /api/cases/{id}/evidence` 返回可下载的 JSON 文件。未完成调查返回 HTTP 409。文件包含冻结快照、调查报告、证据引用、审批状态、工单和审计记录。

## 离线复核

在项目根目录安装 `requirements.txt`，然后运行：

```sh
python -m parcel.evidence PT-61021-evidence.json
```

命令无需服务、数据库或模型。成功时输出 `valid: true`、案件 ID、业务结论和状态，退出 0。文件不可读、超过 2 MB、格式非法或校验失败时退出 1。

## 校验规则

格式标识为 `parceltrace.evidence.v1`。外层字段为 `format`、`payload` 和 `sha256`。摘要对 `payload` 的规范 JSON 计算 SHA256，不接受非有限数值。

验证器先校验摘要，再验证快照契约。离线策略重算 `code`、`label`、`action`、`requires_review` 和证据引用集合。字段类型也必须一致。

审批状态必须满足下表：

| requires_review | status | version | workorder | 审计事件顺序 |
| --- | --- | --- | --- | --- |
| false | closed | 2 | null | import, investigate |
| true | pending | 2 | null | import, investigate |
| true | approved | 3 | 与案件和报告一致的工单 | import, investigate, approve |
| true | rejected | 3 | null | import, investigate, reject |

批准的工单必须且只能包含 `id`、`case_id`、`action`。`id` 为 `WO-<manifest.id>`，`case_id` 等于快照 ID，`action` 等于离线重算的报告动作。

每条审计记录必须属于同一案件。`seq` 必须为严格递增的正整数，布尔值不算整数。数据库对所有案件共享序号，因此同一案件的序号可以有间隔。审计记录包含 `seq`、`case_id`、`at`、`event`、`actor` 和 `note`。

## 校验边界

摘要用于检测内容损坏，不是数字签名。一致性校验可以拒绝互相矛盾的状态，不能证明源端、审计时间或复核人的身份。掌握格式的人仍可重写整份自洽快照和流程记录。模型说明文字不属于重算的策略结果。

审批后重新下载同一入口，可获得包含最终工单和审计的证据包。验证器不修改下载文件。
