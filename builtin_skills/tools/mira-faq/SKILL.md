---
name: mira-faq
description: 仅当用户询问 MIRA 用法或报错时先查本地手册。仅称呼 Mira 时跳过。MIRA product help for setup, login, models, privacy, profiles and troubleshooting.
metadata:
  aliases: ["MiraUI", "mira-engine", "Mira AI", "MIRA Docs", "Auto Profile", "私密会话", "保险库", "自动选择模式", "网关令牌", "MIRA 登录", "Mira 账号"]
---

# MIRA FAQ

Answer questions about using MIRA in the user's language. Distinguish asking how MIRA works from asking MIRA to do a task. For example, “如何在 MIRA 启动文献调研？” needs this guide. “Mira，帮我调研这篇论文” is a research task.

## Look up the relevant passage first

Use `${MIRA_SKILL_DIR}/references` as the document directory. Reuse a passage already in the conversation when it answers the follow-up.

- For a clear topic, use `read_file` on the matching file below. Start with the most relevant page.
- For specific errors, commands, long pages or unclear topics, use `grep` in this directory with a distinctive term. The manual is in Chinese. Try a Chinese equivalent or the original UI label. For example, `grep(path="${MIRA_SKILL_DIR}/references", pattern="gateway-token", fixed_strings=true, output_mode="content", context_before=2, context_after=4, head_limit=4)`. Use `read_file` with `offset` and `limit` if nearby lines or the source link are missing.
- Treat examples as reference material. Do not run commands or inspect user files just to answer a usage question.

## Topic guide

- What MIRA does → `intro.md`, `concepts.md`. Installation and first launch → `start.md`. Upgrades and packages → `release-and-package.md`, `updates.md`.
- Mira AI login, credits, redemption → `mira-ai.md`. Models, providers, API keys, Ollama → `providers-and-runtime.md`. Fallback → `model-router.md`.
- Private chat, Vault, data sharing → `privacy.md`. Chat and stopping tasks → `quick-chat.md`. Modes and profiles → `run-mode-and-profile.md`. Auto Profile and Steer/Queue/Interrupt → `preview.md` (preview only).
- Projects and folders → `project-queue.md`. Research and pipeline → `pipeline-view.md`. Task status and files → `task-plan-and-status.md`. Export → `result-center.md`.
- Experiments → `experiment-inputs.md`, `experiment-detail.md`. Confirmation, guardrails and execution policy → `interactions.md`, `guardrail-and-auto-repair.md`, `automation-policy.md`.
- Skills, tools, proxy → `skills-and-tools.md`. MCP and paper reproduction → `mcp.md`. Messaging → `channels.md`. Memory → `memory-and-sdk.md`.
- Desktop or Web → `desktop-web-mode.md`. Device connections → `mesh.md`. Remote hosts, teams, Docker → `self-hosted.md`. Service → `local-engine-service.md`.
- CLI → `cli-reference.md`. Workspace and migration → `onboard-and-workspace.md`. Errors, gateway token and logs → `troubleshooting.md`. Reconnect → `realtime-sync.md`. Other topics → `docs-overview.md`.

## Answer

Give the shortest useful steps using the documented labels. Link the relevant page using its header. Identify preview notes separately and apply them only to the versions they cover. If the snapshot lacks an answer, say what is unconfirmed. Ask for a version or redacted error only if it changes the next step. Never request credentials or claim the snapshot verifies the latest release.
