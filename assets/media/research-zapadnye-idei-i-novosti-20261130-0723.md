# Исследование: западные идеи и свежие новости — цикл 30.11.2026, 07:23 МСК

**Вопрос:** какие новые западные идеи и проверенные новости можно превратить в практические ролики Orsofey, не повторяя сценарии 02–29.
**Дата:** 30.11.2026, 07:23 МСК. Идеи — 30–90 дней; новости — 23–30.11.2026.
**Уверенность:** высокая по опубликованным правилам и открытому коду, средняя по выбору формата. Платные API, настоящие secrets, внешние exports и production sandbox не запускались.

## Короткий ответ

1. **Основная западная идея:** Codex sandbox переносит ограничения из prompt в OS-enforced permission profile: workspace writes, read-only `.git`/`.codex`, network deny и наследование дочерними процессами. Демонстрация — toy policy runner с безобидными файлами и проверкой обхода через ignored dependency.
2. **Запасная идея:** `strictPluginOnlyCustomization` ограничивает standalone skills, agents, hooks, MCP и extensions, но требует отдельного marketplace allowlist и не доказывает безопасность plugin. Демонстрация — матрица источника и категории без изменения enterprise settings.
3. **Основная новость:** с 01.12.2026 detailed, AI и premium request usage reports получают `user_id` после `username`. Демонстрация — synthetic CSV: positional parser ломается, header-based работает, deleted accounts разделяются, per-row rounding проверяется.
4. **Запасная новость:** Slack secret scanning исключает URLs, не соответствующие incoming-webhook format. Проверять false positives и false negatives на dummy strings, никогда на настоящих webhook secrets.

## Что выяснили

### 1. Прямой угол: sandbox — это OS boundary, а не просьба модели

**Факт:** 18.11.2026 OpenAI опубликовал устройство Codex sandbox. Harness передаёт команду и permission profile в общий API, а macOS, Linux и Windows применяют собственные механизмы ограничений. [OpenAI](https://openai.com/index/inside-the-codex-sandbox/).

**Факт:** built-in `:workspace` разрешает writes внутри workspace, сохраняет `.git` и `.codex` read-only и отключает network. Broad filesystem reads остаются разрешёнными ради SDK, libraries и configuration.

**Факт:** child processes наследуют sandbox constraints, включая descendants, которые переживают исходный процесс. При limited network используется proxy; direct external connections блокируются отдельно на уровне sandbox.

**Факт:** открытый `codex-network-proxy` подтверждает allowlist-first policy, deny precedence и blocked-by-default при отсутствии allow entries. В README отдельно указано: environment proxy variables не заменяют OS enforcement. [Source code](https://raw.githubusercontent.com/openai/codex/main/codex-rs/network-proxy/README.md).

**Оценка:** практическая демонстрация — toy permission runner, а не имитация защиты через текстовый prompt. Проверить source write, `.git` write, `.env` read, network request и дочерний процесс.

### 2. Авторы и люди: permissions должны соответствовать реальной задаче

**Факт:** автор статьи — Michael Bolin. Для photo organization приведён профиль writes только в `~/Pictures` и network deny; для code review — online docs при read-only source.

**Факт:** profiles наследуются и дополняются через tables. Enterprise managed requirements могут запретить `:danger-full-access`, оставляя пользователю выбор только внутри разрешённого набора.

**Факт:** `codex sandbox` доступен отдельно от agent session для проверки profile собственной командой. Это позволяет тестировать boundary до запуска агента.

**Оценка:** Orsofey стоит начать с read-only fixtures и явной матрицы `operation → expected verdict → actual verdict → side effect`. Нельзя считать сам конфиг доказательством enforcement.

### 3. Жалобы и неудачи: writable workspace оставляет обходные пути

**Факт:** OpenAI прямо предупреждает: broad reads могут открыть config files с API keys вне workspace. Network deny снижает exfiltration, но не делает чтение секрета невозможным.

**Факт:** agent может изменить ignored `node_modules/prettier`; `git status` это не покажет. Editor может запустить изменённый formatter уже вне sandbox при сохранении файла.

**Факт:** stdio MCP server не sandboxed автоматически, потому что harness не знает нужные ему ресурсы. Статья предлагает отдельно обернуть pinned server в `codex sandbox` и заранее заполнить npm cache.

**Факт:** deny globs раскрываются в concrete paths перед запуском; новые matching paths не добавляются автоматически во время команды. DNS rebinding также остаётся ограничением proxy, поэтому README требует lower-layer egress для hostile DNS.

**Оценка:** честный блок обязан показать ignored dependency и внешний editor как отдельный trust boundary. Зелёный `git diff` не доказывает отсутствие изменений на диске.

### 4. Деньги: родное окружение дешевле воспроизводить, но дороже проверять

**Факт:** Codex не требует отдельную VM/container для каждой задачи: команды остаются в существующем environment с native toolchain. Это важно для платформенных builds и симуляторов.

**Факт:** network deny блокирует и exfiltration, и легальную установку dependencies. Для offline MCP приходится заранее готовить pinned package cache и data directory.

**Оценка:** экономия на container setup не отменяет стоимость permission design, negative tests и восстановления ignored files. Для незнакомого package лучше disposable environment, чем широкий write на основной машине.

**Догадка:** небольшая библиотека заранее проверенных profiles сократит повторные approvals, но одно слишком широкое наследование может незаметно открыть лишнее. Это гипотеза для отдельного audit, не измеренный результат.

### 5. Новость: `user_id` меняет схему usage reports

**Факт:** 23.11.2026 GitHub объявил, что с 01.12.2026 detailed usage, AI usage и premium request usage reports добавят `user_id` сразу после `username`. Summarized report не меняется. [Changelog](https://github.blog/changelog/2026-11-23-usage-reports-will-include-a-user-id-column-starting-december-1).

**Факт:** изменение затрагивает и exports через REST API. Все columns после `username` сдвигаются на одну позицию вправо, поэтому GitHub рекомендует читать по header name.

**Факт:** `user_id` заполняется для пользователей и bot accounts, но пуст для usage без account. Он сохраняет связь после username change и позволяет различать deleted accounts с пустым `username`.

**Факт:** billing reference на момент исследования описывает текущие fields и пока не содержит новый `user_id`. [Billing reference](https://docs.github.com/billing/reference/billing-reports#usage-report-fields). Поэтому внешнее подтверждение будущей схемы пока **только один источник** — changelog GitHub.

**Оценка:** демо должно сравнить один и тот же synthetic report через positional и header-based parser, не выгружая настоящий billing.

### 6. Люди, жалобы и деньги: точнее attribution, но новые расхождения в totals

**Факт:** usage разных deleted accounts больше не объединяется в одну строку с пустым username. Строки разделяются по `user_id`.

**Факт:** метод расчёта amounts не меняется, но округление выполняется на каждой строке. Поэтому сумма report может немного отличаться в последних decimal places.

**Факт:** `user_id` можно сопоставлять с audit log events. Это полезно для cost center и разбора bot usage, но создаёт ещё один stable account identifier в exports.

**Оценка:** демонстрация должна проверить не только parser, но и reconciliation: сумма строк, различие rounding, deleted user, renamed user, bot и пустой account.

**Догадка:** header-based schema validation с явным списком required columns даст более понятную ошибку при следующем изменении report. Это инженерная рекомендация, не обещание GitHub.

### 7. Запасная идея: plugin-only ограничивает источник, а не доверие

**Факт:** 16.11.2026 GitHub добавил `strictPluginOnlyCustomization` для skills, custom agents, hooks, MCP servers и executable Copilot extensions. Standalone user/project configuration для выбранных категорий блокируется. [Changelog](https://github.blog/changelog/2026-11-16-control-where-github-copilot-customizations-come-from).

**Факт:** plugin-only не является marketplace allowlist. Для ограничения источников нужен `strictKnownMarketplaces`, а для отдельных plugins — `enabledPlugins`. [Managed settings](https://docs.github.com/enterprise-cloud@latest/copilot/how-tos/administer-copilot/manage-for-enterprise/use-managed-settings/manage-plugin-marketplaces-and-plugins).

**Факт:** документация прямо предупреждает: approved marketplace — distribution control, не гарантия безопасности. Нужны code review, MCP permissions и sandbox.

**Оценка:** запасной сюжет — toy policy matrix: standalone MCP, allowed marketplace, disallowed marketplace, managed settings и team exception. Не менять реальные enterprise policies.

### 8. Запасная новость: меньше ложных Slack alerts без ослабления проверки формата

**Факт:** 23.11.2026 GitHub улучшил detector `slack_incoming_webhook_url`: URLs без Slack incoming-webhook format исключаются из matches. [Changelog](https://github.blog/changelog/2026-11-23-secret-scanning-reduces-false-positives-for-slack).

**Факт:** supported patterns documentation разделяет provider patterns, validity checks и push protection capabilities. Наличие detector не означает, что любая строка будет проверена на действительность у provider. [Docs](https://docs.github.com/code-security/secret-scanning/introduction/supported-secret-scanning-patterns).

**Ограничение:** количественного снижения false positives GitHub не опубликовал; независимой проверки нет — **только один источник**. Нельзя обещать отсутствие false negatives.

**Оценка:** запасной сюжет — dummy URL fixtures с expected alert/no-alert и отдельной проверкой, что потенциально секретные строки не попадают в логи.

## Ролики

| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| **Codex sandbox permission profiles** | 18.11 | Toy policy runner | Разрешённый source write проходит, `.git` и network получают verdict | Видна граница OS policy и опасный ignored dependency | **Основная, №30** |
| Plugin-only customizations | 16.11 | Source/category matrix | Standalone MCP заблокирован, allowed plugin проходит | Отделяет distribution от trust | Запасная; enterprise не менять |
| **Usage report `user_id`** | 23.11 | Synthetic CSV migration | Новый column ломает positional parser | Простая поломка с денежной attribution и deleted users | **Основная новость, №31** |
| Slack false-positive reduction | 23.11 | Dummy URL fixtures | Похожий URL больше не alert | Можно проверить precision без секретов | Запасная новость |
| Agent runtime sandbox | 18–24.11 | Уже №25 | Общий runtime уже был | Новый угол только OS enforcement и ignored writes | Не дублировать |
| MCP permissions | 16–28.11 | Уже №19 | Общий manifest и approvals уже были | Plugin-only оставить запасным | — |

## Конкуренты / игроки

| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| Codex sandbox | Native OS-enforced command limits | Открытые компоненты; стоимость остального stack отдельно | Workspace/network profiles и process-tree inheritance | Broad reads, ignored writes, DNS и MCP boundaries |
| Containers / VMs | Отдельное окружение | Образы, dependencies и поддержка | Сильная disposable isolation | Сложнее native toolchain и host integration |
| GitHub plugin policies | Managed customizations distribution | Зависит от Copilot enterprise | Plugin-only и marketplace controls | Не доказывает безопасность plugin |
| GitHub usage reports | Cost и AI usage attribution | Зависит от аккаунта и usage | Stable account IDs и audit-log join | Schema migration, privacy и row rounding |
| GitHub secret scanning | Provider-specific detection | Зависит от плана и settings | Форматные provider detectors | False positives/negatives и разные validity capabilities |

## Что говорят люди

- **OpenAI:** sandbox ограничивает команды, но вредоносное действие всё ещё возможно внутри разрешённого workspace. [Источник](https://openai.com/index/inside-the-codex-sandbox/).
- **OpenAI network proxy:** deny rules выигрывают, а hostile DNS требует дополнительного egress enforcement. [Источник](https://raw.githubusercontent.com/openai/codex/main/codex-rs/network-proxy/README.md).
- **GitHub:** scripts, читающие usage report по column position, нужно перевести на header name до изменения схемы. [Источник](https://github.blog/changelog/2026-11-23-usage-reports-will-include-a-user-id-column-starting-december-1).
- **GitHub Docs:** approved marketplace контролирует distribution, но не гарантирует plugin safety. [Источник](https://docs.github.com/enterprise-cloud@latest/copilot/how-tos/administer-copilot/manage-for-enterprise/use-managed-settings/manage-plugin-marketplaces-and-plugins).
- **RU-контекст:** свежих русскоязычных разборов новых `user_id` и Codex permission profiles через доступные источники не найдено. RU-угол — собственные synthetic CSV и toy runner на Windows без выдуманных ссылок.

## Дыры и проверки перед записью

- Для №30 использовать toy directory с обычным source, `.git`, `.env`, ignored dependency и fake network marker. Не изменять реальный Codex config.
- Записывать ожидаемый и фактический verdict, exit code и side effect отдельно. Toy runner не называть OS sandbox.
- Проверить child process, ignored dependency и файлы, появившиеся после запуска deny glob.
- Не создавать и не выводить настоящие API keys, webhooks и credentials.
- Для №31 использовать synthetic old/new CSV с фиктивными IDs и маленькими amounts. Не запрашивать реальный billing export.
- Проверить positional failure, header-based migration, deleted/renamed/bot accounts, empty account и per-row rounding reconciliation.
- Billing reference пока не содержит `user_id`: не утверждать, что новая схема уже доступна до даты rollout.
- Не запускать тяжёлые модели: все демонстрации лёгкие и подходят для 16 ГБ RAM и Iris Xe.
- Просмотры и удержание чужих YouTube-роликов не проверялись; выбор тем — редакционная оценка.

## Решение для orsofey-scenarist

### Основная западная идея

**Название:** «Агент может менять проект. Что sandbox запрещает на самом деле».
**Крючок:** source write и `.git` write получают разные verdicts, а ignored dependency показывает оставшуюся дыру.
**Петля:** profile → command → OS enforcement → side-effect audit; финал показывает, почему `git diff` не закрывает проверку.
**Файлы:** `scenariy-30-codex-sandbox-permission-profile.{json,docx}`, `scenariy-30-suflyor.txt`.

### Запасная идея

**Название:** «Plugin approved — значит безопасно? Нет, и вот почему».
**Условие:** toy source/category matrix; не менять enterprise settings и не устанавливать plugins.

### Основная новость

**Название:** «Один новый столбец сломал billing parser. Проверь до первого числа».
**Крючок:** positional parser читает не ту сумму, header-based продолжает работать на synthetic CSV.
**Петля:** schema → users → rounding → reconciliation; финал различает корректный parser и совпавший total.
**Файлы:** `scenariy-31-usage-report-user-id-schema.{json,docx}`, `scenariy-31-suflyor.txt`.

### Запасная новость

**Название:** «Похожий на Slack webhook URL больше не должен быть alert».
**Условие:** только dummy strings; отдельно проверять alert/no-alert и отсутствие secrets в логах.

## Источники

1. [OpenAI — Inside the Codex sandbox](https://openai.com/index/inside-the-codex-sandbox/) — 18.11.2026, profiles, limitations и OS implementations.
2. [Codex network proxy — README](https://raw.githubusercontent.com/openai/codex/main/codex-rs/network-proxy/README.md) — открытый enforcement code и security notes.
3. [GitHub — Usage report `user_id`](https://github.blog/changelog/2026-11-23-usage-reports-will-include-a-user-id-column-starting-december-1) — 23.11.2026, rollout, schema и rounding; только один источник.
4. [GitHub — Billing reports reference](https://docs.github.com/billing/reference/billing-reports#usage-report-fields) — текущие fields и отличия report types.
5. [GitHub — Plugin customization controls](https://github.blog/changelog/2026-11-16-control-where-github-copilot-customizations-come-from) — 16.11.2026, plugin-only categories.
6. [GitHub — Managed plugin settings](https://docs.github.com/enterprise-cloud@latest/copilot/how-tos/administer-copilot/manage-for-enterprise/use-managed-settings/manage-plugin-marketplaces-and-plugins) — marketplace restrictions и safety warning.
7. [GitHub — Slack false positives](https://github.blog/changelog/2026-11-23-secret-scanning-reduces-false-positives-for-slack) — 23.11.2026, detector improvement; только один источник.
8. [GitHub — Supported secret patterns](https://docs.github.com/code-security/secret-scanning/introduction/supported-secret-scanning-patterns) — capabilities и validity limitations.
