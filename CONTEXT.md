# Argus Orchestration

Argus управляет командами ИИ-агентов, которые выполняют проверяемую работу в изолированных проектах и передают изменения через контролируемый процесс интеграции.

## Projects and teams

**Project**:
Изолированная область работы Argus, связывающая один Repository с Team, правилами, задачами, лимитами и историей.
_Avoid_: Workspace, repo, tenant

**Selected Project**:
Project, выбранный пользователем как цель по умолчанию для последующих CLI-команд; выбор не меняет состояние Project.
_Avoid_: Active Project, current repo

**Repository**:
Git-источник, над которым работает Project. Один Repository может быть обнаружен через разные пути, но сохраняет единую идентичность для координации ресурсов.
_Avoid_: Project, codebase

**Team**:
Согласованная конфигурация AgentProfiles, включающая ровно одного Lead Agent.
_Avoid_: Crew, swarm

**RoleTemplate**:
Версионированное описание назначения, допустимых задач и максимальных полномочий роли.
_Avoid_: Agent, persona, role prompt

**AgentProfile**:
Настройка конкретного участника Team, связывающая RoleTemplate с моделью, инструкциями и лимитами.
_Avoid_: Role, running agent

**AgentInstance**:
Временное исполнение AgentProfile в рамках одного Attempt и одного Project.
_Avoid_: AgentProfile, persistent agent

**Lead Agent**:
Единственный обязательный AgentProfile Team, отвечающий за планирование, делегирование и перепланирование в пределах системных политик.
_Avoid_: CEO, master agent, main model

## Work

**Goal**:
Желаемый результат, сформулированный пользователем для Project.
_Avoid_: Prompt, Task

**Plan**:
Версионированный граф Tasks, предложенный для достижения Goal.
_Avoid_: Todo list, workflow

**Task**:
Ограниченная часть Plan с зависимостями, критериями приёмки и требуемыми ресурсами.
_Avoid_: Goal, prompt, job

**TaskProposal**:
Типизированное предложение создать или изменить Task, которое ещё не является частью утверждённого Plan.
_Avoid_: Task, direct assignment

**Attempt**:
Одна сохраняемая попытка выполнить Task с конкретным AgentInstance.
_Avoid_: Task, retry counter

**ChangeSet**:
Зафиксированный результат Attempt, включающий изменения, commit, отчёт и результаты проверок.
_Avoid_: Diff, response, patch

**Workspace**:
Изолированное рабочее представление Repository, принадлежащее одной Task и сохраняемое между её Attempts до завершения или восстановления.
_Avoid_: Project, permanent agent directory

## Resources and decisions

**ResourceClaim**:
Запрос Task на чтение или запись канонического пути либо области Repository.
_Avoid_: Permission, completed lock

**ResourceLease**:
Ограниченное во времени владение удовлетворённым ResourceClaim, известное пользователю как lock.
_Avoid_: Permanent lock, file-only lock

**LockExpansionProposal**:
Запрос выполняемой Task расширить текущий набор ResourceLeases на дополнительные пути.
_Avoid_: Implicit edit, automatic lock

**ReleasePolicy**:
Правило, определяющее AgentProfile и условия, необходимые для принятия ReleaseDecision.
_Avoid_: Model unlock, hard-coded reviewer

**ReleaseDecision**:
Типизированное решение назначенного AgentProfile о принятии, доработке, отклонении или эскалации ChangeSet.
_Avoid_: Direct unlock, review text

**Gate**:
Обязательное автоматическое или человеческое разрешение продолжить рискованный переход жизненного цикла.
_Avoid_: Review, lock

**Audit Log**:
Неизменяемая история переходов состояния, решений агентов и действий человека внутри Project.
_Avoid_: Chat history, application log

## Models

**ProviderProfile**:
Пользовательская конфигурация доступа к поставщику моделей и объявленным им возможностям без хранения секрета в Project.
_Avoid_: Model, project secret

**ModelProfile**:
Идентификатор модели и её проверенные возможности в рамках ProviderProfile.
_Avoid_: ProviderProfile, AgentProfile
