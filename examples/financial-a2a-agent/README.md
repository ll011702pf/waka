# 中文财报分析 A2A Agent（Demo）

这是一个专门适配 **WAKA** `A2AClientManager` 的轻量级外部 A2A 服务，用于在本地或服务器上快速演示 **“WAKA 主控 Agent 通过标准 A2A 协议委派子任务给外部财报分析 Agent”**。

## 1. 启动服务

直接使用 WAKA 后端已有的虚拟环境即可启动（默认监听 `0.0.0.0:8099`，并自动读取 `api/config.yaml` 中的大模型配置）：

```bash
cd /Users/waka/Downloads/源码/imooc-mas/waka/examples/financial-a2a-agent
../../api/.venv/bin/python server.py
```

如需自定义端口或大模型配置，可通过环境变量覆盖：

```bash
A2A_PORT=8099 LLM_BASE_URL=https://api.edgefn.net/v1 LLM_API_KEY=你的key LLM_MODEL=DeepSeek-V4-Flash ../../api/.venv/bin/python server.py
```

## 2. 验证接口

```bash
curl http://127.0.0.1:8099/.well-known/agent-card.json
```

## 3. 在 WAKA 中配置接入

打开 WAKA 前端 **设置 → A2A 服务器 → 添加服务器**，填写 Base URL：

- **WAKA 跑在本地 Docker（macOS）**：填写 `http://host.docker.internal:8099`
- **WAKA 与本服务跑在同一台云服务器**：
  - 若 WAKA 在 Docker 里，填写 `http://host.docker.internal:8099`（或容器宿主机内网 IP）
  - 若有公网/独立部署，填写 `http://<服务器IP>:8099`

保存并启用后，即可在对话中让 WAKA 调用外部“中文财报分析专家 Agent”完成财报解读任务。
