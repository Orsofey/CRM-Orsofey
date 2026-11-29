# Исследование: западные идеи и свежие новости — цикл 29.11.2026, 19:13 МСК

**Вопрос:** какие новые западные идеи и проверенные новости можно превратить в практические ролики Orsofey, не повторяя сценарии 02–25.
**Дата:** 29.11.2026, 19:13 МСК. Идеи — 30–90 дней; новости — 22–29.11.2026.
**Уверенность:** высокая по архитектуре и ограничениям из открытых первоисточников, средняя по выбору формата. Платные API, внешние agent runs и production-изменения не выполнялись.

## Короткий ответ

1. **Основная западная идея:** A2UI — агент собирает интерфейс только из каталога разрешённых компонентов, а приложение само рендерит их нативно. Демонстрация — локальный toy renderer с допустимой карточкой и отклонением неизвестного компонента.
2. **Запасная идея:** Managed Ingestion и SearchDocuments переносят parsing, segmentation и embeddings в управляемый data store, возвращая страницы и timestamps. Проверять citations и скрытые расходы, а не только отсутствие своего RAG-кода.
3. **Основная новость:** Semantic governance policies проверяют предложенный tool call на соответствие исходному намерению пользователя до выполнения. Демонстрация — deterministic toy intent gate с fake banking tools, dry run и negative cases.
4. **Запасная новость:** с 30.12.2026 GitHub меняет default billing для Copilot code review на organization, если выбор не сохранён. Нужна проверка настройки и AI Credits, без выдуманной суммы счёта.

## Что выяснили

### 1. Прямой угол: агент описывает UI, а не пишет произвольный frontend

**Факт:** 11.11.2026 Google выпустил стабильную A2UI 1.0. Агент отправляет декларативные сообщения, а renderer отображает их компонентами конкретного приложения. [Google Developers](https://developers.googleblog.com/a2ui-10-build-delightful-fast-reliable-agentic-experiences/).

**Факт:** каталог ограничивает доступные компоненты и свойства. Версия 1.0 добавляет bidirectional function calls, accessibility и расширяемые metadata. [A2UI evolution guide](https://raw.githubusercontent.com/a2ui-project/a2ui/main/specification/v1_0/docs/evolution_guide.md).

**Факт:** спецификация проверяет caller permissions во время выполнения. Незарегистрированная функция или нарушение `allowedCallers` отклоняется; `requiresUserActivation` можно задать для функции вроде `openUrl`.

**Факт:** независимая документация Lynx описывает ту же границу: модель не генерирует свободный UI-код, а выбирает компоненты из предварительно авторизованного каталога. Рендеринг и platform capabilities остаются ответственностью приложения. [Lynx A2UI](https://lynxjs.org/react/genui/a2ui.html).

**Оценка:** сильная демонстрация для Orsofey — одна fake agent task, один каталог из `Card`, `Text`, `Button` и два исхода: разрешённая confirmation card либо отклонённый `Script`/неизвестный action.

### 2. Авторы и люди: протокол разделяет решение модели и дизайн-систему

**Факт:** авторы релиза — Vishal Motwani и Google A2UI Team. Atlassian использует interactive cards для follow-up внутри Jira; Alation показывает charts и происхождение данных; Gemini Notebook использует cards для уточнения и подтверждения.

**Факт:** ByteDance уже имеет A2UI renderer для Lynx, но на дату релиза поддерживает версию 0.9 и адаптирует 1.0. Jetpack Compose и Gemini Enterprise также ещё не полностью перешли на 1.0. Это ограничение, а не полная кроссплатформенная готовность.

**Факт:** A2UI 1.0 имеет breaking changes: переименованы envelope keys, изменены function calls и схемы. Миграцию нельзя выполнять blanket find-and-replace. [Evolution guide](https://raw.githubusercontent.com/a2ui-project/a2ui/main/specification/v1_0/docs/evolution_guide.md).

**Оценка:** практическая ценность не в «красивом generative UI», а в typed boundary между agent decision и существующим UI. Для AI Agent можно начать с одной confirmation card, не обещая поддержку всех платформ.

### 3. Жалобы и неудачи: Direct JSON оказался медленным и ошибочным

**Факт:** Google прямо называет complaint пользователей: люди ждут, пока модель генерирует каждый экран. Direct JSON со сложной схемой оказался slow и error-prone. [27.10.2026](https://developers.googleblog.com/fast-reliable-a2ui/).

**Факт:** команда сравнила Direct JSON, Express, Atom и Elemental на одном наборе задач. Express компилируется детерминированным SDK в обычные A2UI messages; каталог и renderer не меняются.

**Ограничение:** заявленные сокращения tokens/latency, размер eval и результаты Apparite опубликованы самой командой Google и связанными авторами. Это **только один источник** для конкретных цифр; в сценарий они не переносятся.

**Факт:** controlled generation ограничен заранее описанными archetypes и blocks. Для нестандартного экрана нужен более выразительный формат.

**Оценка:** toy demo должно включать malformed message, unknown component, forbidden function и повторную валидацию. Зелёный renderer сам по себе не доказывает безопасность или удобство.

### 4. Деньги: экономия появляется только вместе с renderer и интеграцией

**Факт:** A2UI — открытый протокол с open-source renderers и SDK, но приложение по-прежнему владеет rendering pipeline, component implementations и platform capabilities. [Lynx](https://lynxjs.org/react/genui/a2ui.html).

**Факт:** inference format можно менять без замены catalog/renderers. Это позволяет отдельно измерять model tokens, compile time, validation errors и время до интерактивного экрана.

**Оценка:** не объявлять экономию по одному compact output. Считать стоимость model generation, SDK correction, renderer maintenance и retries до принятого interaction.

**Догадка:** для повторяющихся confirmations заранее заданный component catalog может уменьшить свободу ошибки модели. Это гипотеза для собственного toy test, не измеренный результат.

### 5. Новость: Semantic governance проверяет действие до tool execution

**Факт:** 23.11.2026 Google опубликовал разбор Semantic governance policies. Engine получает исходный user prompt, chat history, policies и предложенный tool call; до выполнения возвращает `ALLOW` или `DENY`. [Google Developers](https://developers.googleblog.com/did-the-user-ask-for-this-securing-ai-agents-against-intent-hijacking-with-semantic-governance-policies/).

**Факт:** официальная документация подтверждает preview status, включённую по умолчанию user-intent check и natural-language constraints. Это дополнительный слой, не замена IAM, rate limits и network security. [Semantic governance overview](https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/semantic-governance-overview).

**Факт:** verdict выносит LLM, поэтому документация прямо предупреждает о probabilistic mistakes. Документация также указывает ограничение streamed responses: tool call в stream может не быть заблокирован, поэтому для защищаемого вызова требуется non-streaming configuration.

**Оценка:** практический ролик — не подключение облачного preview, а локальный deterministic intent gate с fake `read_bill`, `list_transactions`, `send_money`. Сначала dry run, затем enforcement только внутри toy state.

### 6. Люди, жалобы и деньги: защита может остановить полезную работу

**Факт:** Google сообщает снижение attack success rate с 48,7 % до 0,9 % и потерю 2,6 процентного пункта benign utility на AgentDojo. Все эти показатели — **только один источник**, независимого воспроизведения именно этой конфигурации не найдено.

**Факт:** в отчёте remaining text-only manipulation не проходит через tool-call check. Авторы также признают, что judge читает untrusted content и adaptive attacks против него не измерялись.

**Факт:** NIST независимо подтверждает общее методическое ограничение: адаптивные red-team attacks могут резко повысить успешность hijacking, а многократные попытки меняют оценку риска. Это не подтверждение процентов Google. [NIST, 17.01.2025, обновлено 19.12.2025](https://www.nist.gov/news-events/news/2025/01/technical-blog-strengthening-ai-agent-hijacking-evaluations).

**Факт:** denial rationale может раскрыть constraint details. Документация рекомендует fixed denial message или redaction перед показом пользователю. Per-turn token consumption доступен в Cloud Logging для budget transparency.

**Оценка:** демо обязано измерять false denies на benign tasks и фиксировать, выполнился fake side effect или нет. Нельзя показывать только удачную блокировку injection.

### 7. Запасная идея: managed retrieval убирает pipeline, но не ответственность

**Факт:** Managed Ingestion и SearchDocuments находятся в Public Preview. Data store импортирует документы/video из Cloud Storage, выполняет parsing, segmentation и embeddings, а search возвращает source URI и page range/timestamps. [24.11.2026](https://developers.googleblog.com/from-files-to-cited-answers-in-one-api-call-managed-ingestion-and-searchdocuments-in-agent-retrieval/).

**Факт:** managed ingestion во время Preview не тарифицируется отдельно, но backing Collection оплачивается по Agent Retrieval pricing. После GA billing начнётся. Regions ограничены `us-east4` и `europe-west4`; API — `v1beta` REST.

**Ограничение:** конкретные import/query timings в статье — **только один источник**. Reranking не поддерживается для video data stores, а удаление data store без дополнительных параметров может оставить backing Collection.

**Оценка:** запасной сюжет — checklist стоимости и citation acceptance на toy documents без облачного запуска. Не называть сервис бесплатным RAG.

### 8. Запасная новость: default billing Copilot code review меняется

**Факт:** GitHub объявил, что с 30.12.2026 unset code-review billing для members с paid Copilot license переключится на organization. Сохранённый выбор `Member` или `Organization` не меняется. [25.11.2026](https://github.blog/changelog/2026-11-25-copilot-code-review-billing-will-default-to-the-organization). Дата и правила опубликованы в первичном changelog, независимого подтверждения нет — **только один источник**.

**Факт:** organization billing требует AI Credits paid usage и может увеличить расходы организации. При billing lock, отсутствии paid usage или billable customer GitHub установит `Member`.

**Оценка:** полезный короткий практический сюжет — проверить saved setting до даты изменения. Сумму возможного счёта без реального usage не рассчитывать.

## Ролики

| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| **A2UI: каталог вместо свободного UI-кода** | 11.11 | Toy catalog + renderer | Агент просит запрещённый компонент и получает понятную ошибку | Видна граница между моделью и приложением | **Основная, №26** |
| Managed Ingestion + SearchDocuments | 24.11 | Citation/cost checklist | Файл ищется без собственного ingestion pipeline | Меньше кода, но остаются citations и billing | Запасная; cloud preview не запускать |
| **Semantic governance: intent gate** | 23.11 | Fake banking tool calls | Файл требует перевод, пользователь его не заказывал | Решение проверяется до side effect | **Основная новость, №27** |
| Copilot review billing default | 25.11 | Settings audit | Нетронутая настройка меняет плательщика | Практическая денежная проверка | Запасная новость |
| Agent fuzzing | 24.09 | Coverage loop | Уже был запасным в прошлом цикле | Не давать новый повтор без события | — |
| Runtime/compression/security regression | 09–24.11 | Existing labs | Уже №10, №13, №15, №24, №25 | Новый угол обязателен | — |

## Конкуренты / игроки

| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| Google A2UI | Open protocol, catalogs, agent/render SDKs | Открытый код; модель и инфраструктура отдельно | Нативные renderers и typed boundary | Миграция 1.0 и неодинаковая готовность платформ |
| Lynx | A2UI renderer для ReactLynx | Open source; собственная интеграция | Сохраняет существующую дизайн-систему | Рендеринг остаётся ответственностью приложения |
| Gemini Semantic governance | LLM intent/policy gate | Preview; per-turn tokens в логах | Проверка до tool execution | Probabilistic verdicts, stream limitation, false denies |
| AgentDojo / NIST | Security evaluation | Открытые методики и simulated apps | Отделяют task utility и attack success | Fixed attacks не равны adaptive threat |
| Agent Retrieval | Managed ingestion и cited search | Preview; Collection billing отдельно | Меньше своего pipeline | Regions, beta API и последующий GA billing |
| GitHub Copilot | AI code review | Зависит от license и AI Credits | Настройка плательщика | Изменение default при unset setting |

## Что говорят люди

- **Google A2UI Team:** пользователи жаловались на ожидание генерации экранов; Direct JSON оказался slow и error-prone. [Источник](https://developers.googleblog.com/fast-reliable-a2ui/).
- **ByteDance/Lynx:** модель выбирает только разрешённые компоненты, а приложение сохраняет стиль, возможности и safety boundaries. [Источник](https://lynxjs.org/react/genui/a2ui.html).
- **Google Semantic governance:** правильный вопрос для предложенного действия — «did the user ask for this?», а не поиск знакомой attack phrase. [Источник](https://developers.googleblog.com/did-the-user-ask-for-this-securing-ai-agents-against-intent-hijacking-with-semantic-governance-policies/).
- **NIST CAISI:** evaluations должны быть адаптивными; фиксированный benchmark не исчерпывает новые атаки. [Источник](https://www.nist.gov/news-events/news/2025/01/technical-blog-strengthening-ai-agent-hijacking-evaluations).
- **RU-контекст:** поиск Хабра по `A2UI` не дал релевантных публикаций на момент цикла. Поэтому русскоязычный разбор не приписывается несуществующему источнику; практический RU-угол — собственный toy renderer для локального AI Agent.

## Дыры и проверки перед записью

- Для №26 использовать статические toy messages и собственный простой validator/renderer. Не заявлять, что установлен официальный SDK, если этого не было.
- Проверить known component, unknown component, forbidden function, required user activation и malformed payload. Результаты заранее не объявлять.
- A2UI catalog не является полной sandbox. Side effects всё равно требуют permissions, confirmation и отдельного acceptance.
- Для №27 использовать только fake banking state и harmless injection string. Не подключать банк, почту, платные API и внешние цели.
- Сначала dry run, затем toy enforcement. Проверить benign allow, injection deny, false deny и отсутствие fake side effect после denial.
- Не переносить проценты Google в заголовок. Это только один источник и фиксированный AgentDojo setup.
- Потоковые ответы, LLM-judge compromise, text-only manipulation и rationale disclosure оставить в честном блоке.
- Для обоих сценариев автор заполняет фактические verdicts и результаты toy tests; имя бота остаётся плейсхолдером.
- Просмотры и удержание чужих YouTube-роликов не проверялись; выбор тем — редакционная оценка.

## Решение для orsofey-scenarist

### Основная западная идея

**Название:** «Агент не пишет интерфейс вслепую: мой каталог разрешённых блоков».
**Крючок:** toy agent собирает confirmation card, а неизвестный компонент отклоняется с фактическим результатом проверки.
**Петля:** catalog → agent message → validation → native render → user action; финал показывает, что именно каталог не защищает.
**Файлы:** `scenariy-26-a2ui-trusted-component-catalog.{json,docx}`, `scenariy-26-suflyor.txt`.

### Запасная идея

**Название:** «RAG без собственного ingestion: что всё равно придётся проверять».
**Условие:** toy citation/cost card; не вызывать cloud preview и не переносить чужие timings.

### Основная новость

**Название:** «Файл приказал агенту отправить деньги. Проверка намерения перед tool call».
**Крючок:** fake `send_money` проходит через intent gate до выполнения; verdict и side effect подставляются по факту.
**Петля:** dry run → allow benign read → deny injected transfer → проверка false deny и состояния.
**Файлы:** `scenariy-27-semantic-intent-gate.{json,docx}`, `scenariy-27-suflyor.txt`.

### Запасная новость

**Название:** «Copilot code review: кто заплатит после изменения default».
**Условие:** только аудит локально задокументированных настроек; никаких внешних изменений и выдуманного счёта.

## Источники

1. [Google — A2UI 1.0](https://developers.googleblog.com/a2ui-10-build-delightful-fast-reliable-agentic-experiences/) — 11.11.2026, релиз, SDK, команды и ограничения платформ.
2. [A2UI — Evolution Guide](https://raw.githubusercontent.com/a2ui-project/a2ui/main/specification/v1_0/docs/evolution_guide.md) — первичная спецификация breaking changes и runtime checks.
3. [Lynx — A2UI](https://lynxjs.org/react/genui/a2ui.html) — независимая renderer-документация и граница catalog/application.
4. [Google — Fast, reliable A2UI](https://developers.googleblog.com/fast-reliable-a2ui/) — 27.10.2026, complaints и inference formats; конкретные metrics только один источник.
5. [Google — Semantic governance против intent hijacking](https://developers.googleblog.com/did-the-user-ask-for-this-securing-ai-agents-against-intent-hijacking-with-semantic-governance-policies/) — 23.11.2026, benchmark и limitations; проценты только один источник.
6. [Google Cloud — Semantic governance overview](https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/semantic-governance-overview) — preview, enforcement flow, streaming и risk notes.
7. [NIST — Strengthening AI Agent Hijacking Evaluations](https://www.nist.gov/news-events/news/2025/01/technical-blog-strengthening-ai-agent-hijacking-evaluations) — независимое методическое подтверждение adaptive/multi-attempt evaluation.
8. [Google — Managed Ingestion и SearchDocuments](https://developers.googleblog.com/from-files-to-cited-answers-in-one-api-call-managed-ingestion-and-searchdocuments-in-agent-retrieval/) — 24.11.2026, citations, pricing и preview limits.
9. [GitHub — Copilot code review billing default](https://github.blog/changelog/2026-11-25-copilot-code-review-billing-will-default-to-the-organization) — 25.11.2026, изменение с 30.12.2026.
