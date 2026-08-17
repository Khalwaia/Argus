---
status: accepted
---

# Изолировать выполнение по Project и планировать справедливо

Каждый Project владеет своим Team assignment, Task Graph, runtime state, worktrees, лимитами и Audit Log, а AgentInstance всегда принадлежит одному Project. Глобальный Scheduler применяет project quotas и справедливую очередь, чтобы один активный Project не занял всех агентов; общий Repository identity при этом предотвращает обход locks через повторную регистрацию того же Git-репозитория.
