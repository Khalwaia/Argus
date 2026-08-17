---
status: accepted
---

# Описывать команды и providers декларативно

Team состоит из версионированных RoleTemplates и индивидуальных AgentProfiles и обязана иметь ровно одного Lead Agent; пользовательские роли создаются YAML-конфигурацией без Python-плагина. ProviderProfiles поддерживают официальный и личные OpenAI-compatible endpoints, хранятся вне недоверенного Project и могут назначаться каждому AgentProfile независимо.
