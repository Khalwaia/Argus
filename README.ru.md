# Argus

[![CI](https://github.com/Khalwaia/Argus/actions/workflows/ci.yml/badge.svg)](https://github.com/Khalwaia/Argus/actions/workflows/ci.yml)
[![Лицензия](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pyproject.toml)

Argus — open-source local-first оркестратор команд ИИ-агентов для разработки. Он позволяет
агентам работать параллельно, сохраняя каждое изменение изолированным, проверяемым и
под детерминированным контролем.

[English version](README.md)

> [!IMPORTANT]
> Argus находится на стадии pre-alpha. Основа CLI уже готова, но выполнение задач агентами
> ещё не реализовано. Актуальные границы и этапы описаны в [плане разработки](PLAN.md).

## Зачем нужен Argus

Многие агентные системы координируют одновременные изменения только с помощью prompts.
Argus дополняет решения моделей детерминированными механизмами безопасности:

- каждая Task выполняется в собственной Git-ветке и worktree;
- Projects изолируют команды, задачи, историю, worktrees, locks и бюджеты;
- запись в файлы и каталоги защищена сохраняемыми Resource Leases;
- выбранный AgentProfile, например Reviewer с заданной моделью, формирует типизированный
  ReleaseDecision до освобождения locks;
- Integration Queue последовательно переносит изменения в общую ветку;
- модель предлагает действие, а доверенный код проверяет и применяет его.

## Конфигурация и onboarding

Базовая Team состоит из четырёх настраиваемых AgentProfiles: Architect, Coder, Tester и
Reviewer. Ровно один Lead Agent обязателен. В M1 доступны декларативные пользовательские
роли, индивидуальное назначение provider/model, настраиваемая ReleasePolicy, изолированная
регистрация Projects и явные миграции конфигурации.

Интерактивный onboarding запускается внутри Git Repository:

```console
argus init .
argus doctor
argus demo
```

Для скриптов и CI предусмотрена команда `argus init . --preset default --yes`.
ProviderProfiles хранятся в пользовательской конфигурации и переиспользуются между
Projects без записи credentials в Repository. Полный CLI-сценарий описан в
[руководстве по конфигурации и миграциям M1](docs/configuration.md).

Выполнение агентов и проверка соединения с provider начинаются в M2; сейчас `argus demo`
выполняет локальный smoke test конфигурации и не обращается к model endpoint.

## Быстрый запуск текущей версии

Argus пока не опубликован в PyPI. Версию для разработки можно запустить из рабочей копии:

```console
git clone https://github.com/Khalwaia/Argus.git
cd Argus
uv sync --all-groups
uv run argus --help
uv run argus --version
uv run argus demo
```

Для разработки нужны Python 3.12+ и [uv](https://docs.astral.sh/uv/).

## Архитектура и roadmap

Первая версия — Python CLI и modular monolith на SQLite и `asyncio`. Runtime worktrees
хранятся в пользовательском каталоге состояния Argus, а не внутри зарегистрированных
репозиториев. Первые реальные adapter seams появятся у model providers, state storage и
execution environments.

- [План разработки](PLAN.md)
- [Единый язык проекта](CONTEXT.md)
- [Архитектурные решения](docs/adr/)

Этапы разработки:

1. open-source foundation;
2. конфигурация, Projects, Teams и onboarding;
3. providers и вертикальный срез одной Task;
4. Resource Leases и безопасный параллелизм;
5. review и integration gates;
6. защита execution и public alpha.

## Участие и безопасность

Мы приветствуем вклад в проект. Перед изменениями прочитайте [CONTRIBUTING.md](CONTRIBUTING.md)
и [Code of Conduct](CODE_OF_CONDUCT.md). Об уязвимостях сообщайте согласно
[SECURITY.md](SECURITY.md), а не через публичный issue.

Argus распространяется по лицензии [Apache License 2.0](LICENSE).
