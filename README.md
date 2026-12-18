# ZJSearch

[![License](https://img.shields.io/badge/License-AGPL--3.0%20(upstream)%20%2B%20Apache--2.0%20Commons%20Clause%20(theme)-blue)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)

ZJSearch 是 [SearXNG](https://github.com/searxng/searxng) 的 fork：从零构建的 **ZJSearch React 主题** + **AI 研究助手（DeepResearch）**，隐私友好的元搜索引擎。开发规范见 [AGENTS.md](AGENTS.md)，审计手册见 [AUDIT.md](AUDIT.md)。

## 特性

- **隐私元搜索**：继承 SearXNG，不追踪、不画像用户
- **ZJSearch 主题**：React 19 + TypeScript + Vite + Tailwind v4 全新界面（服务端只渲染数据壳，React 渲染 100% 界面），遵循家族 DESIGN.md 设计契约
- **AI 研究助手（DeepResearch）**：LLM 驱动的多步研究 agent，内置无头浏览器页面阅读、embedding 与 rerank 服务
- **服务端知识库**：研究的全部产物（会话、事件时间线、来源全文、附件文档、记忆、引文）由**服务端**落库——SQLite + zvec（BM25 + 向量双路召回），运行结束即自动写入，无需前端回传；前端只读展示。支持跨会话 recall、来源「见于 N 次研究」徽标、同主题 primer 归并与 LLM 标签归一化
- **增强引擎**：药典 ChP、PubMed（API Key）、Brave Search API、Google PSE 等
- **搜索增强插件**：高级搜索语法（`site:`、`intitle:`、`&&`/`||` 等）、BM25 重排序
- **PWA** 支持

## 快速开始

### Docker（推荐）

```bash
docker run --name zjsearch -p 8080:8888 -d hezhijie0327/zjsearch:latest
```

### 本地开发

```bash
./manage pyenv.install          # Python venv（./local/py3）
make themes.zjsearch            # pnpm install + vite 构建主题
make run                        # 开发实例 http://127.0.0.1:8888

# 主题开发（HMR，代理 API 到 :8888）
make themes.zjsearch.dev

# 指定开发配置启动
SEARXNG_SETTINGS_PATH=$PWD/client/zjsearch/dev-settings.yml ./manage webapp.run
```

主题客户端在 `client/zjsearch/`（pnpm workspace）； lint/审计：`make themes.zjsearch.lint`、`pnpm run audit`。

## 配置 / 用法

- **`searx/settings.yml` 上游冻结**：本分支不修改它；配置放在部署自己的 settings 文件（开发用 `client/zjsearch/dev-settings.yml`）
- AI 功能经 `ZJSEARCH_AI_KEY` 与 `zjsearch.llm` / `zjsearch.embedding` / `zjsearch.rerank` 配置端点
- **全局禁用 AI**：`zjsearch.feature.ai_search.enabled: false` + `zjsearch.feature.ai_overview.enabled: false` —— 首页只剩经典搜索框、结果页无 AI Overview 卡、AI 接管/会话页/调试台一律 404、知识库入口随 `ai_search` 一并隐藏；服务端路由同步不注册（未配置 `zjsearch.llm` 时效果相同）
- **服务端知识库**经 `zjsearch.store` 配置（`enabled: true` + `path`；`path` 缺省落 `~/.cache/searxng/zjsearch-store/`，一个目录即一个库）。必须**单 worker** 部署（granian 默认即单 worker；zvec 持进程级锁）。`enabled: false`（或未装 zvec）时 AI 研究照常运行但**不落库**：知识库入口从界面隐藏、`/knowledge` 404、`recall_history` 不注册、历史会话不持久
- **独立入口（上游零改动）**：生产入口是 `searx.zjsearch.webapp:app`——它 import 上游完成全部基建初始化，然后接管路由表：SearXNG 的匿名 API 面（`format=csv|rss`、`/autocompleter`、`/config`、`/metrics`、`/stats/errors` 等）**不存在**；`searx/webapp.py` 无任何 fork 改动（直跑它 = 纯净上游）。`make run` / Dockerfile 已指向新入口
- **REST API（`/api/v1/*`，路径全为名词、方法即动词）**：`GET|POST /api/v1/search?format=html|json|csv|rss`（页面与 API 合一）、`POST /api/v1/runs`（AI 研究 NDJSON 流，`mode=overview` 即 AI Overview）、`POST /api/v1/runs/<key>/{stream,control,keepalive,journal}`、`POST /api/v1/{decision,embeddings,rerank,browser}`、`GET /api/v1/suggest`、`GET /api/v1/config`、`GET /api/v1/engines`、`GET|PATCH|DELETE /api/v1/preferences`、`GET|POST /api/v1/keys` + `DELETE /api/v1/keys/<id>`、`GET /api/v1/accounts` + `DELETE /api/v1/accounts/<account>`（管理员）、`GET /api/v1/stats` + `DELETE /api/v1/stats`（管理员重置）、`GET /api/v1/favicon`（签名字节代理）+ `POST /api/v1/favicon`（取图标 URL）、`GET /api/v1/image`、`POST /api/v1/files/upload`（附件文档由服务端解析）、知识库 `GET /api/v1/kb/health`、`POST /api/v1/kb/{query,search,recall,ingest}`、`DELETE /api/v1/kb/items` + `DELETE /api/v1/kb`。页面只剩：`/`（`/preferences`、`/stats` 也回这个壳，抽屉数据由 `/api/v1` 提供）、`/knowledge`、`/thread/<id>`、`/debug/*`、`/login*`、`/logout` 与机器人文档（`/robots.txt`、`/manifest.json`、`/opensearch.xml`、`/favicon.ico`、`/sw.js`）——上游的 `/search`、`/info/*`、`/healthz`、`/client<token>.css`、`/rss.xsl`、`/clear_cookies`、`/favicon_proxy`、`/image`、`/engine_descriptions.json` 全部撤掉
- **鉴权（`zjsearch.auth`）**：`mode: anonymous`（缺省 = 全站共享一个公共账户，行为与历史版本一致）或 `mode: oidc`（`zjsearch.auth.oidc: {issuer, client_id, client_secret}`——标准 OIDC 授权码流程，Cloudflare Zero Trust 可直接接入；未认证页面 302 登录页、`/api/v1/*` 401）
- **偏好设置落在账户库内**：`/preferences` 的保存不再写一串 cookie——服务端把上游序列化出的偏好文档存进账户行（`GET|PATCH|DELETE /api/v1/preferences`）；`oidc` 模式按账户存，`anonymous` 模式回落 cookie。界面语言不再读部署配置的 `ui.default_locale`，只按浏览器 `Accept-Language`（仅 en / zh-CN 两套）
- **APIKey**：登录后在知识库「管理」页创建（`GET|POST|DELETE /api/v1/keys`），`curl -H "Authorization: Bearer zjsk_..." https://<host>/api/v1/search?q=test` —— 密钥**等同登录**（全功能，数据按归属账户隔离），明文仅创建时显示一次
- 默认主题 `default_theme: zjsearch`，需开启全部 search formats（含 json）

## 文档

- [AGENTS.md](AGENTS.md) — 开发规范、架构约定与 Gotchas（英文）
- [AUDIT.md](AUDIT.md) — 审计手册（Lighthouse 门禁、AI 故障 UX 等）
- [SearXNG 官方文档](https://docs.searxng.org/) — 上游安装与配置指南

## License

混合许可：上游 SearXNG 文件保持 **AGPL-3.0**（见 [LICENSE](LICENSE)）；主题原创文件（`client/zjsearch/`、`searx/templates/zjsearch/`、`searx/zjsearch/` 等新增 Python 代码）为 **Apache-2.0 WITH Commons-Clause-1.0**，逐文件以 SPDX 头标注。
