---
status: accepted
---

# Управлять locks детерминированными resource leases

Конфликты путей предотвращает детерминированный Lease Manager с атомарными read/write leases, heartbeat и recovery, а не договорённость LLM-агентов. Настраиваемый AgentProfile выносит типизированный ReleaseDecision, но Lease Manager освобождает ресурс только после проверки ReleasePolicy и состояния ChangeSet; падение агента переводит lease в `orphaned`, а не снимает его автоматически.
