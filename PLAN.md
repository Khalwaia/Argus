# План разработки Argus

Статус: согласован 18 августа 2026 года.

Argus — local-first система управления командой ИИ-агентов, которая планирует и выполняет изменения в Git-репозиториях с изоляцией рабочих пространств, контролем ресурсов, проверяемыми полномочиями и участием человека в рискованных решениях.

Связанные документы:

- [CONTEXT.md](CONTEXT.md) — единый язык проекта;
- [ADR-0001](docs/adr/0001-local-first-modular-monolith.md) — форма приложения и базовый стек;
- [ADR-0002](docs/adr/0002-task-scoped-git-worktrees.md) — Git worktree на каждую задачу;
- [ADR-0003](docs/adr/0003-deterministic-resource-leases.md) — locks и их освобождение;
- [ADR-0004](docs/adr/0004-declarative-teams-and-provider-profiles.md) — роли, агенты и провайдеры;
- [ADR-0005](docs/adr/0005-project-isolation-and-fair-scheduling.md) — изоляция проектов.

## 1. Цели

Первая публичная версия должна позволять пользователю:

1. Установить Argus и пройти первоначальную настройку без ручного развёртывания PostgreSQL, Redis или отдельного сервера.
2. Зарегистрировать один или несколько Git-проектов и управлять ими независимо.
3. Начать с базовой команды `Architect`, `Coder`, `Tester`, `Reviewer`.
4. Создавать собственные роли и индивидуально настраивать каждого агента.
5. Назначить ровно одного обязательного Lead Agent; в базовом шаблоне это Architect.
6. Подключить официальный или собственный OpenAI-compatible provider и назначать разные модели разным агентам.
7. Параллельно выполнять независимые задачи в отдельных Git worktrees.
8. Не допускать конкурентную запись в одни и те же файлы или каталоги.
9. Настроить, какой AgentProfile принимает решение об освобождении locks; например, Reviewer с выбранной пользователем моделью.
10. Проверить, принять или отклонить ChangeSet до изменения основной ветки.
11. Восстановить работу после падения процесса без потери worktree, истории и locks.

## 2. Не входит в первый MVP

- постоянный облачный control plane;
- обязательный веб-интерфейс;
- распределённое выполнение на нескольких машинах;
- маркетплейс исполняемых плагинов;
- полностью автономное изменение основной ветки без настраиваемого Gate;
- прямые переговоры агентов, обходящие Orchestrator;
- общая память между проектами по умолчанию.

## 3. Обязательные инварианты

1. Model output никогда напрямую не изменяет состояние Scheduler, Lease Manager или Git-интеграции. Оно преобразуется в типизированное предложение и валидируется детерминированным кодом.
2. В Team существует ровно один Lead Agent. Его имя, RoleTemplate, ProviderProfile и модель настраиваются.
3. AgentInstance принадлежит одному Project и одному Attempt. Контекст другого Project ему недоступен.
4. Каждая выполняемая Task получает собственные branch и Git worktree. Ни один агент не работает непосредственно в основной ветке.
5. Любой изменённый путь должен покрываться активным write Resource Lease этой Task.
6. Пересекающиеся write leases не могут быть активны одновременно в одном Repository.
7. Worktree не считается заменой lock: безопасность обеспечивается совместно leases, изоляцией worktree, разрешениями инструментов и Diff Guard.
8. Task запускается только после завершения зависимостей и атомарного получения необходимых leases.
9. Завершение работы агента не освобождает lease. Освобождение происходит по ReleaseDecision назначенного AgentProfile после фиксации результата либо по явному abort/recovery flow.
10. AgentProfile не выполняет unlock самостоятельно: он выносит ReleaseDecision, а Lease Manager проверяет состояние Attempt, ChangeSet и ReleasePolicy.
11. Locks переживают перезапуск Argus. Потеря heartbeat переводит их в `orphaned`, но не передаёт ресурс другому агенту автоматически.
12. Интеграция ChangeSets в общую ветку выполняется последовательно.
13. Provider secrets не хранятся в проектном репозитории.
14. Project не может без явного разрешения использовать контекст, Team, AgentInstance, workspace или секреты другого Project.
15. Все переходы состояния, решения агентов и действия человека записываются в Audit Log.

## 4. Модель команды

### 4.1 RoleTemplate

RoleTemplate описывает назначение роли, принимаемые типы задач, инструкции, допустимые инструменты, максимальные полномочия, формат результата и ограничения. Встроенные шаблоны версионируются и не меняются для существующей конфигурации без явного upgrade.

Базовые RoleTemplates:

- `builtin:architect@1` — планирование, декомпозиция, делегирование и перепланирование;
- `builtin:coder@1` — реализация ограниченного ChangeSet;
- `builtin:tester@1` — создание и изменение тестов, анализ результатов проверок;
- `builtin:reviewer@1` — проверка ChangeSet и вынесение решения.

Пользовательские роли создаются декларативно через YAML и prompt-файлы. Для создания роли не требуется писать Python-код.

### 4.2 AgentProfile и AgentInstance

AgentProfile связывает RoleTemplate с конкретными настройками:

- provider и model;
- system instructions;
- набор инструментов в пределах разрешений роли;
- лимиты стоимости, токенов, времени и попыток;
- правила контекста;
- максимальный параллелизм;
- поддерживаемые типы задач.

AgentInstance создаётся только для конкретного Attempt и уничтожается после его завершения. Argus не держит постоянно запущенную копию каждого агента в каждом проекте.

Несколько AgentProfiles могут использовать один RoleTemplate. Например, проект может иметь `coder_fast` и `coder_deep` с разными моделями и бюджетами.

### 4.3 Lead Agent

Team обязана ссылаться ровно на один AgentProfile как на Lead Agent. Он утверждает Plan, принимает TaskProposals, выбирает исполнителей и запускает перепланирование, но не может обходить Policy Engine, Lease Manager или Human Gate.

### 4.4 ReleasePolicy

ReleasePolicy определяет, кто имеет право вынести ReleaseDecision для удерживаемых ресурсов. В MVP выбирается один AgentProfile, обычно Reviewer; модель выбирается через настройки этого профиля.

Пример:

```yaml
locks:
  release_policy:
    approver: reviewer_strict
    require: approved_and_integrated
    fallback: lead
    fallback_after: 30m
```

Поддерживаемые решения:

- `approve` — ChangeSet принят; после успешной интеграции leases освобождаются;
- `rework` — leases сохраняются, Task возвращается исполнителю;
- `reject` — ChangeSet отклонён, Task закрывается через безопасный abort flow;
- `escalate` — требуется Lead Agent или Human Gate.

Fallback не снимает locks автоматически. Он только передаёт право вынести новое решение другому утверждённому субъекту.

## 5. Система проектов

Project — основная область изоляции и управления. Он содержит ссылку на Repository, Team, Policy, Task Graph, историю запусков и лимиты.

```text
Argus
├── Project A
│   ├── Team A
│   ├── Tasks / Attempts
│   ├── Worktrees
│   └── Audit Log
└── Project B
    ├── Team B
    ├── Tasks / Attempts
    ├── Worktrees
    └── Audit Log
```

Требования к Project:

- стабильный `project_id`, не зависящий только от пути на диске;
- состояния `active`, `paused`, `archived`;
- собственные лимиты concurrency, бюджета и provider usage;
- отдельные Task Graph, Audit Log и рабочие каталоги;
- возможность использовать общий TeamTemplate, не копируя постоянно работающих агентов;
- запрет межпроектной передачи контекста по умолчанию;
- удаление регистрации Project не удаляет пользовательский Repository.

ProviderProfiles и RoleTemplates могут быть пользовательскими глобальными настройками. Project ссылается на них по идентификатору и может задавать безопасные overrides.

Для защиты от noisy-neighbor Scheduler применяет одновременно:

- глобальный `max_concurrency`;
- `max_concurrency` каждого Project;
- лимиты RoleTemplate и AgentProfile;
- provider rate limits;
- справедливую очередь между активными проектами.

Если один Repository ошибочно зарегистрирован как два Project, leases всё равно координируются по каноническому Repository identity, чтобы два Project не могли конкурентно менять одинаковые пути.

## 6. OpenAI-compatible providers

ProviderProfile хранит несекретную конфигурацию подключения:

- протокол `openai-chat-completions` или `openai-responses`;
- `base_url`;
- ссылку на secret в environment или OS keyring;
- дополнительные headers через безопасные ссылки на secrets;
- модели;
- timeout, retries и rate limits;
- объявленные capabilities.

Capability matrix включает как минимум:

- tool calling;
- streaming;
- structured outputs / JSON schema;
- vision;
- reasoning controls;
- model listing.

Команда `argus provider test` проверяет соединение и поддерживаемые возможности. Endpoint `/models` считается необязательным: пользователь может указать model id вручную.

Проектная конфигурация не может незаметно подменить пользовательский `base_url` или получить credential другого ProviderProfile. Первый доступ недоверенного Project к provider требует подтверждения.

## 7. Жизненный цикл Goal и Task

```text
Goal submitted
      │
      ▼
Lead Agent creates versioned Plan / Task Graph
      │
      ▼
Scheduler selects ready Tasks fairly across Projects
      │
      ▼
Lease Manager atomically acquires Resource Claims
      │
      ▼
Workspace Manager creates branch + task-scoped worktree
      │
      ▼
AgentInstance executes Attempt
      │
      ├── needs another path → LockExpansionProposal
      │                          │
      │                          └── approve / wait / reject
      ▼
Commit + ChangeSet + checks
      │
      ▼
Configured approver emits ReleaseDecision
      │
      ├── rework → retain leases and workspace
      ├── escalate → Lead Agent / Human Gate
      └── approve → serial integration → release leases
```

Минимальные состояния Task:

```text
planned → waiting_dependencies → waiting_resources → ready
        → running → awaiting_review → integrating
        → completed | rework | failed | cancelled
```

Attempt хранит собственные состояния и не подменяет состояние Task. Повторная попытка создаёт новый Attempt, сохраняя историю предыдущей.

## 8. Параллельная работа и resource leases

ResourceClaim задаётся каноническим Repository identity, путём или префиксом каталога и режимом `read`/`write`.

- Несколько read leases совместимы.
- Write lease конфликтует с read и write lease на том же пути.
- Lease каталога конфликтует с leases его дочерних путей.
- Получение набора ресурсов атомарно: Task получает весь необходимый набор или не получает ничего.
- Новые файлы требуют lease на сам путь или родительский префикс.
- Выход через symlink за пределы Repository запрещён.

Если агент обнаружил дополнительный файл, он создаёт LockExpansionProposal. До его подтверждения и фактического получения lease запись в этот путь запрещена.

Lease имеет heartbeat и срок действия. Просроченный lease становится `orphaned`; recovery flow сначала останавливает AgentInstance и замораживает Workspace, затем передаёт решение настроенному approver, Lead Agent или человеку.

## 9. Git worktrees и интеграция

Worktree создаётся на каждую Task, а не закрепляется навсегда за агентом:

```text
state/argus/projects/<project_id>/worktrees/<task_id>/
branch: argus/<run_id>/<task_id>-<slug>
```

Runtime worktrees находятся вне пользовательского Repository, чтобы не загрязнять каждый проект служебными каталогами. Проектный Repository содержит только коммитируемую конфигурацию `.argus/`.

Правила:

- исходная точка Task фиксируется commit hash;
- AgentInstance пишет только в task worktree;
- Tester и Reviewer получают read-only доступ к ChangeSet или отдельный проверочный worktree от commit;
- Diff Guard сверяет все изменённые пути с write leases;
- интеграция выполняется через Integration Queue;
- после успешной интеграции и ReleaseDecision worktree очищается;
- при ошибке, rework или crash worktree сохраняется до recovery/retention cleanup;
- основная ветка не изменяется напрямую агентом.

## 10. Модули и seams

Первая версия строится как modular monolith. Основные глубокие модули:

| Модуль | Интерфейс | Скрываемая сложность |
|---|---|---|
| `Orchestrator` | submit, resume, approve, cancel, inspect | жизненный цикл Goal, Task и Attempt |
| `ProjectRegistry` | register, select, pause, archive | identity, конфигурация и изоляция проектов |
| `TeamRegistry` | resolve, validate | RoleTemplates, AgentProfiles, обязательный Lead Agent |
| `ProviderRegistry` | add, resolve, test | secrets, protocols, capabilities и доверие Project |
| `Scheduler` | enqueue, next, complete | DAG, fair scheduling, quotas и concurrency |
| `LeaseManager` | acquire, renew, decide_release, recover | атомарные конфликты путей и orphaned leases |
| `WorkspaceManager` | create, freeze, inspect, dispose | branches, worktrees и восстановление |
| `ModelGateway` | generate structured agent result | Responses/Chat adapters и capability negotiation |
| `DiffGuard` | validate ChangeSet | canonical paths, scopes и запрещённые изменения |
| `IntegrationQueue` | stage, validate, integrate | serial merge/rebase и quality gates |
| `AuditLog` | append, query | неизменяемая история решений и действий |
| `Onboarding` | init, doctor, migrate | detection, presets и безопасная настройка |

Не вводим отдельный seam только ради одного адаптера. Первые реальные seams с несколькими адаптерами: ModelGateway, state storage и execution environment.

## 11. Стек первой версии

- Python 3.12+;
- `uv` для окружения и зависимостей;
- Typer для CLI;
- Pydantic для конфигураций и типизированных результатов моделей;
- SQLite для local-first state, транзакций leases и Audit Log;
- `asyncio` для параллельного Scheduler;
- Git CLI и worktrees;
- pytest, Ruff и mypy;
- Docker executor как усиление изоляции после первого вертикального среза.

FastAPI, PostgreSQL и Redis не являются зависимостями MVP. Они могут появиться как адаптеры после стабилизации интерфейсов ядра.

## 12. Первый запуск

Основной путь разработчика:

```bash
uvx argus-agent init
argus doctor
argus project add .
argus run "Добавь авторизацию пользователей"
```

`argus init`:

1. Проверяет Git и окружение.
2. Предлагает создать или выбрать ProviderProfile.
3. Проверяет endpoint, credential и capabilities.
4. Создаёт базовую Team из четырёх AgentProfiles.
5. Позволяет выбрать Lead Agent и approver для ReleasePolicy.
6. Определяет язык проекта и команды проверок.
7. Записывает проектную конфигурацию `.argus/`.
8. Запускает безопасный smoke test.

Обязательные вспомогательные команды:

```text
argus demo
argus doctor
argus project add|list|select|pause|archive
argus team show|validate
argus role create
argus agent add|configure
argus provider add|list|test
argus lock list|inspect|recover
argus run|status|resume|cancel
```

Для CI предусмотрен неинтерактивный режим `argus init --preset default --yes`.

Целевой показатель onboarding: новый пользователь видит успешный `argus demo` менее чем за пять минут и запускает реальный Goal после настройки одного provider.

## 13. Конфигурация и хранение

Разделяем данные по уровню доверия:

- Project config: `.argus/project.yaml`, `.argus/team.yaml`, пользовательские роли и prompts; допускается хранение в Git.
- User config: ProviderProfiles, ссылки на secrets и глобальные предпочтения; не хранится в Project.
- Runtime state: SQLite, worktrees, логи и временные артефакты в пользовательском state directory с namespace по `project_id`.
- Secrets: environment или OS keyring; никогда не записываются в Project config и Audit Log.

Версии схем конфигурации обязательны. Миграции выполняются явно через `argus config migrate`; существующие шаблоны не обновляются молча.

## 14. Этапы разработки

### M0 — Open-source foundation

Результат:

- Git-репозиторий и Python package skeleton;
- Apache-2.0;
- README на английском и `README.ru.md`;
- CONTRIBUTING, SECURITY и Code of Conduct;
- CI: lint, types, unit tests и security scan;
- принятые domain glossary и ADRs.

Критерий выхода: чистая установка, `argus --help`, зелёный CI на Linux/macOS/Windows.

### M1 — Configuration, projects and onboarding

Результат:

- versioned configuration;
- ProjectRegistry и переключение активного Project;
- базовая Team из четырёх ролей;
- пользовательские RoleTemplates и AgentProfiles;
- обязательный Lead Agent и настраиваемая ReleasePolicy;
- `init`, `doctor`, `demo`.

Критерий выхода: чистый пользователь создаёт два изолированных Project, переиспользует ProviderProfile и проходит demo менее чем за пять минут.

### M2 — Providers and single-task vertical slice

Результат:

- официальный и пользовательский OpenAI-compatible ProviderProfile;
- Chat Completions и Responses adapters;
- capability validation;
- один Goal → Plan → Task → Attempt;
- task-scoped worktree, commit, ChangeSet, review decision и ручная интеграция.

Критерий выхода: разные AgentProfiles могут использовать разные providers/models, а основная ветка не меняется до Gate.

### M3 — Leases and safe parallelism

Результат:

- Task Graph и dependency scheduling;
- атомарные read/write leases;
- heartbeat, orphaned state и recovery;
- LockExpansionProposal;
- параллельные worktrees;
- Diff Guard;
- fair scheduling и project quotas.

Критерий выхода: непересекающиеся Task выполняются параллельно, пересекающиеся ожидают, а второй Project не вытесняет первый из Scheduler.

### M4 — Quality and integration loop

Результат:

- Coder → Tester → Reviewer flow;
- настраиваемый approver AgentProfile;
- `approve`, `rework`, `reject`, `escalate`;
- последовательная Integration Queue;
- retries, budgets и TaskProposals;
- Human Gates.

Критерий выхода: leases снимаются только после валидного ReleaseDecision и интеграции либо безопасного abort/recovery.

### M5 — Execution security

Результат:

- контейнерный executor;
- read-only mounts и ограниченные write scopes;
- network deny-by-default;
- фильтрация environment/secrets;
- protected paths и risk policies.

Критерий выхода: попытка изменить путь без lease, прочитать чужой Project или вывести secret блокируется и фиксируется в Audit Log.

### M6 — Public alpha

Результат:

- публичный GitHub repository;
- GitHub Releases и PyPI package;
- бинарники Linux/macOS/Windows, если упаковка стабильна;
- Docker image;
- примеры собственных ролей и providers;
- migration guide и публичный roadmap.

Критерий выхода: новый внешний пользователь воспроизводит quickstart и успешно выполняет задачу в тестовом Repository.

## 15. Стратегия тестирования

- Unit tests для переходов Task/Attempt, политик, canonical paths и capability validation.
- Property-based tests для Task Graph, атомарности leases, конфликтов путей и fair scheduling.
- Integration tests во временных Git repositories для branches, worktrees, commits, recovery и Integration Queue.
- Fake ModelGateway для воспроизводимых orchestration tests без API-ключей.
- Contract tests для Chat Completions и Responses adapters.
- Failure-injection tests: падение worker, Lead Agent, approver, provider и процесса между commit и unlock.
- Security tests для symlink escape, запрещённых paths, secret redaction и недоверенной конфигурации Project.
- End-to-end tests базовой команды и пользовательской роли.

## 16. Definition of Done для MVP

MVP готов, когда одновременно выполняются все условия:

1. Установка и demo занимают менее пяти минут.
2. Можно зарегистрировать несколько изолированных Project и настроить справедливые лимиты.
3. Доступна базовая Team и пользовательские роли.
4. Team без ровно одного Lead Agent не запускается.
5. Каждый AgentProfile может использовать собственный provider/model.
6. Работает пользовательский OpenAI-compatible endpoint.
7. Task выполняются только в отдельных Git worktrees.
8. Независимые Task работают параллельно; конфликтующие ResourceClaims ожидают.
9. Дополнительный путь требует LockExpansionProposal.
10. Approver для ReleasePolicy выбирается через AgentProfile и может использовать любую настроенную модель.
11. Lease не снимается при простом завершении worker и переживает crash.
12. Ни один неразрешённый diff не интегрируется.
13. Основная ветка изменяется только через Integration Queue и Gate.
14. Действия полностью видны в Audit Log.
15. CI и документация позволяют внешнему участнику внести изменение.

## 17. Открытые организационные решения

До первой публикации необходимо выбрать:

- GitHub owner: личный аккаунт или организация;
- окончательное имя GitHub repository;
- уникальное имя пакета на PyPI, так как `Argus` широко используется;
- каналы коммуникации и правила governance после появления участников.

Эти решения не блокируют разработку ядра.
