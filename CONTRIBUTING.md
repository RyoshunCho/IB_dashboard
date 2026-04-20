# 贡献指南

感谢你对 IB Dashboard 感兴趣！以下是参与项目的方式。

## 快速开始

1. **Fork 本仓库** 到你的 GitHub 账户
2. **Clone 你的 Fork** 到本地
3. 按照 README 的「快速开始」配置开发环境
4. 创建分支进行开发：`git checkout -b feature/你的功能名`
5. 提交更改并推送到你的 Fork
6. 在本仓库发起 **Pull Request**

## 开发环境要求

- Python 3.11+
- PostgreSQL 15
- Redis 7+
- Node.js 18+

## 配置

复制 `config/.env.example` 为 `config/.env` 并填入你的 IB FlexQuery 凭证：

```bash
cp config/.env.example config/.env
# 编辑 config/.env，填入 IB_QUERY_ID 和 IB_TOKEN
```

> ⚠️ `config/.env` 已被 `.gitignore` 排除，**切勿将其提交**。

## 提交规范

- 使用清晰的中文或英文提交信息
- 一个 PR 专注于一个功能或修复
- 如有 UI 变更，建议附上截图

## 问题反馈

遇到 Bug 或有新功能建议，欢迎提交 Issue。
