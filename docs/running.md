# 运行与打包

默认单票调查台地址为 <http://127.0.0.1:8766>。批次对账台地址为 <http://127.0.0.1:8767/lab.html>，承运模拟服务使用 8768。

## 使用独立演示数据库

已调查快照会复用保存的报告。更换模型后，如需重演，先在 PowerShell 中指定新的数据库，再启动：

```powershell
$env:PARCEL_DB="$PWD/var/interview-02.sqlite"
./start.cmd
```

也可导入[示例快照](../examples/incomplete-feed.json)，使用新的 `id`。

## 使用模型选择工具

安装并运行 Ollama，下载模型，然后启动单票调查台：

```powershell
ollama pull qwen2.5:0.5b
./start.cmd model
```

批次对账使用 `./lab.cmd --model`。Linux 和 macOS 在安装依赖后运行 `python lab.py --model`。

使用其他支持 JSON Schema 的 OpenAI 兼容服务时，设置 `PARCEL_MODEL_URL` 为以 `/v1` 结尾的地址，并设置 `PARCEL_MODEL_NAME`。需要凭证时设置 `PARCEL_MODEL_KEY`，再启动普通入口。额度、超时或格式错误触发策略降级，调查轨迹标记 model、policy 或 fallback。

## 运行容器

在项目根目录运行：

```sh
docker build -t parceltrace .
docker run --rm -p 127.0.0.1:8766:8766 -v parceltrace-data:/app/var parceltrace
```

项目没有用户认证和租户隔离，容器示例将端口绑定到回环地址。执行结果需在目标 Docker 环境验证。

## 打包源码

提交需要打包的修改，然后运行：

```sh
python scripts/package.py v1.0.0
```

脚本只归档 Git 提交，不包含数据库、环境变量和虚拟环境。标签发布步骤见[验证与指标复现](validation.md)。
