# Исследование: западные идеи и свежие новости — цикл 29.11.2026, 14:05 МСК

**Вопрос:** какие новые западные идеи и проверенные новости можно превратить в практические ролики Orsofey, не повторяя сценарии 02–23.
**Дата:** 29.11.2026, 14:05 МСК. Идеи — 30–90 дней; новости — 22–29.11.2026.
**Уверенность:** высокая по наличию методик в первичных источниках, средняя по выбору формата. Платные agent runs, fuzzing и production-изменения не выполнялись.

## Короткий ответ

1. **Основная западная идея:** измерять стоимость полной задачи, а не длину одного tool response. Демонстрация — один fixture с raw/selective/aggressive compression и учётом recovery.
2. **Запасная идея:** coverage-guided fuzzing с agent decisions и deterministic tools. Только toy parser в disposable environment, без arbitrary build commands и внешних целей.
3. **Основная новость:** iFood Remote Agents Platform. Демонстрация — toy async API с deterministic pre/post, sandbox boundary и Structured Outputs.
4. **Запасная новость:** GitHub issue statuses и repository boards. Общий статус для человека и агента, но без изменения реальных репозиториев.

## Что выяснили

### 1. Прямой угол: короткий tool response не равен дешёвой задаче

**Факт:** GitHub показал случай, когда сокращение вывода заставляло модель заново открывать оригинал или повторять команду. Локальная экономия увеличивала полные turns и стоимость. Это результат конкретной интеграции и workloads, не универсальный verdict для compression. [02.09.2026](https://github.blog/ai-and-ml/github-copilot/how-we-make-ai-coding-more-cost-efficient-without-sacrificing-task-quality/).

**Факт:** shipped policy сохраняет source-like и arbitrary output, реорганизует search results без потерь и сжимает только повторяющийся noise. Полный оригинал остаётся доступным через recovery path.

**Факт:** документация RTK также предупреждает: bash output bytes — только часть input tokens и всего счёта; сообщаемые savings являются оценками. [RTK docs](https://www.rtk-ai.app/docs).

**Оценка:** сильный формат — один fixture с тремя политиками и полной карточкой: output bytes, recovery, model calls, tokens, wall time и принятый результат.

### 2. Авторы и люди: сжимать нужно по типу информации

**Факт:** GitHub использовал offline agentic coding benchmarks и последующие controlled online experiments. Конкретные проценты зависят от продукта и эксперимента и здесь не используются: это только один источник.

**Факт:** ранние версии были слишком агрессивными. Например, `git diff` перестали сжимать, потому что агент открывал оригинал для восстановления нужной информации.

**Факт:** удаление неиспользуемых line-number prefixes не меняет сам source. Это более безопасная оптимизация, чем удаление фактического содержимого.

**Факт, RU-контекст:** эксперимент Arseniy Potapov показывает, что стоимость зависит от surface интерфейса и возвращаемых данных, а не только от CLI/MCP. Одинаковые операции дают другой результат; байты логов не равны байтам контекста. [Хабр, 13.11.2026](https://habr.com/ru/companies/otus/articles/1104712/).

**Оценка:** selective compressor должен решать по типу output, а не по одному максимальному размеру.

### 3. Жалобы и неудачи: prompt compression меняет поведение незаметно

**Факт:** при сокращении task-tool prompt offline evaluation пропустила регрессию: независимые agents стали выполняться последовательно. Online experiment остановили, добавили behavior regression test и исправили формулировку. [GitHub](https://github.blog/ai-and-ml/github-copilot/how-we-make-ai-coding-more-cost-efficient-without-sacrificing-task-quality/).

**Факт:** перенос более коротких file-tool instructions из code review в Copilot CLI увеличил стоимость, поэтому изменение не выпустили. Эффект нужно измерять на конкретной поверхности.

**Оценка:** в демо нельзя считать только стоимость. Нужны acceptance результата и behavior checks: чтение diff, обработка ошибки, параллельность, восстановление полного output.

### 4. Деньги: оптимизировать нужно работу, а не модель

**Факт:** GitHub доставляет завершённые background results непосредственно в tool-result format и объединяет подходящие notifications. Это убирает retrieval-only model turn без сжатия содержимого.

**Факт:** стоимость одной задачи складывается из prompt, history, output tokens и повторных попыток. Локальные байты лишь один компонент.

**Оценка:** сначала убирать детерминированные лишние turns и неиспользуемое форматирование, затем осторожно сжимать noise. Не выдумывать экономию по количеству строк.

**Догадка:** selective compression может помочь на noisy build logs и навредить на diff и незнакомых ошибках. Это проверяется собственным fixture, а не переносом чужих процентов.

### 5. Новость: iFood превратил coding agent внутренний runtime в API

**Факт:** iFood описывает REST API для запуска agentic coding task: prompt и environment requirements поступают наружу, выполнение идёт в isolated remote sandbox, результат забирается позже. [OpenAI, 24.11.2026](https://openai.com/business/customer-stories/ifood).

**Факт:** deterministic steps выполняют cloning, importing skills, branch setup, publishing merge request и artifacts. Между ними находится agentic execution.

**Факт:** Structured Outputs используется для заданного контракта положительного или отрицательного результата. Это помогает классифицировать ответ, но не доказывает правильность кода.

**Оценка:** практическая демонстрация — toy async API: create run, persist ID, status, contract validation и fake artifacts. Никакого реального GitLab, AWS или платной модели.

### 6. Люди и деньги: масштаб определяется runtime и стоимостью run

**Факт:** iFood выбрал модель по совокупности intelligence, efficiency и execution speed. Асинхронность позволяет запускать routine work без постоянного наблюдения.

**Ограничение:** репозитории, runs, tokens, средняя стоимость и удвоение исправлений публикуются только OpenAI/iFood. Независимой проверки нет, поэтому эти цифры не переносятся в сценарий.

**Факт, RU-контекст:** Governed Agent Runtime также разделяет предложение модели, допустимость runtime и подтверждённое конечное состояние. Автор подчёркивает, что правильное действие не гарантирует правильное объяснение. [Хабр, 08.11.2026](https://habr.com/ru/articles/1105178/).

**Оценка:** при масштабировании нужны contract, isolated execution, idempotency и журнал стоимости принятого результата, а не только prompt.

### 7. Жалобы и неудачи: structured ответ не гарантирует результат

**Факт:** Structured Outputs задаёт форму результата. Но acceptance кода зависит от diff, tests и фактического состояния.

**Оценка:** toy lab должен включать malformed output, повторное получение того же run, timeout и попытку создать дубликат. Retry не должен публиковать второй merge request.

**Оценка:** sandbox с нужными toolchain и ограниченными правами остаётся необходимостью, даже если API красиво возвращает JSON.

### 8. Запасная идея: agent fuzzing — это coverage loop, а не один harness

**Факт:** GitHub Security Lab Taskflow запускает AFL++, анализирует coverage, добавляет seeds, улучшает harness и сохраняет corpus между кампаниями. [24.09.2026](https://github.blog/security/application-security/ai-powered-fuzzing-with-the-github-security-lab-taskflow-agent/).

**Факт:** plateau detection останавливает рост времени после малых приростов. Crash reports различают vulnerability, harness_bug, timeout, OOM и другие verdicts. Suggested patches требуют review.

**Факт:** автор предупреждает об arbitrary LLM-selected build commands и требует disposable environment без elevated privileges. [Security warning](https://github.com/GitHubSecurityLab/seclab-taskflows-fuzzing).

**Оценка:** запасной сюжет — toy parser с маленьким budget и ручной triage. Никаких внешних repositories, arbitrary commands или exploit payloads.

### 9. Запасная новость: статусы issues становятся общим контекстом

**Факт:** GitHub добавил Backlog, Todo, In progress, In review, Done, Not planned и Duplicate. Доступны GraphQL, REST и MCP. Draft/open PR и назначение agent меняют статусы автоматически. [23.11.2026](https://github.blog/changelog/2026-11-23-issue-statuses-and-repository-boards-are-in-public-preview).

**Факт:** repository saved views получили board layout с группировкой и изменением статуса. Это public preview.

**Оценка:** полезный запасной UI для Pixel Siege или agent workflow, но основной не выбран из-за пересечения с canvas из №22.

## Ролики

| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| **Полная стоимость compression** | 02.09 | Raw/selective/aggressive fixture | Короткий лог привёл к повторному запуску | Показывает скрытую цену локальной экономии | **Основная, №24** |
| Agent fuzzing loop | 24.09 | Toy parser + coverage | Agent ищет непокрытую ветку | Видна работа после первого harness | Запасная; только disposable lab |
| **Agent runtime как API** | 24.11 | Toy async API | Результат приходит позже по контракту | Понятные deterministic boundaries и errors | **Основная новость, №25** |
| Issue statuses/boards | 23.11 | Agent triage | Статус меняется вместе с agent/PR | Общий UI для workflow | Запасная новость |
| Budget cap | 03.10 | Fake billing | Следующий вызов после лимита | Уже №18 | — |
| Acceptance/evidence | 11–25.11 | Order lab | Главный test упал | Уже №16 | — |
| Canvas | 24.09 | Shared work surface | Ручная правка актуального состояния | Уже №22 | — |

## Конкуренты / игроки

| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| GitHub Copilot | Selective compression и orchestration | Зависит от продукта и usage | Offline + online evaluation и behavior checks | Эффект различается по workflow |
| RTK | Output filtering и analytics | Зависит от edition | Явно разделяет bytes, input tokens и счёт | Recovery может съесть локальную выгоду |
| GitHub Security Lab | Autonomous fuzzing | Инфраструктура и model usage | Coverage loop, corpus и triage | Arbitrary commands и ошибки verdicts |
| OpenAI / iFood | Remote agent runtime | Пример enterprise; цифры только одного кейса | Sandbox, async API, Structured Outputs | Нет независимой проверки масштаба |
| GitHub Issues | Statuses и repository boards | Public preview | Общий статус для agents и людей | Пересекается с canvas |

## Что говорят люди

- **GitHub:** если удалённая информация нужна, модель заново открывает оригинал или повторяет команду. Поэтому оптимизируют полную задачу. [Источник](https://github.blog/ai-and-ml/github-copilot/how-we-make-ai-coding-more-cost-efficient-without-sacrificing-task-quality/).
- **RTK:** bash output — только один компонент input tokens и счёта; savings — оценки. [Источник](https://www.rtk-ai.app/docs).
- **iFood:** deterministic steps обрамляют agentic execution, а Structured Outputs задаёт контракт результата. Это один customer story. [Источник](https://openai.com/business/customer-stories/ifood).
- **RU, Arseniy Potapov:** важнее surface интерфейса и возвращаемые данные, чем сам способ доступа; байты логов не равны контексту. [Источник](https://habr.com/ru/companies/otus/articles/1104712/).
- **RU, Governed Agent Runtime:** правильное действие не гарантирует правильное объяснение; факты и пояснения модели разделяются. [Источник](https://habr.com/ru/articles/1105178/).

## Дыры и проверки перед записью

- Для №24 использовать toy fixture с заранее известным failing test и полным оригиналом логов. Не менять production RTK и agent configuration.
- Считать recovery, model calls, tokens, wall time и принятый результат, а не только сжатые байты.
- Проверить diff, незнакомую ошибку, параллельность и полный recovery path. Результат заранее не объявлять.
- Для №25 использовать toy async API и fake sandbox. Не подключать GitLab, AWS и платные модели.
- Проверить malformed result, retry, duplicate prevention и контракт отрицательного исхода.
- Масштабные цифры iFood не повторять без пометки «только один источник».
- Для fuzzing не запускать arbitrary build commands, внешние кампании и exploit payloads.
- Просмотры и удержание чужих YouTube-роликов не проверялись; выбор тем — редакционная оценка.

## Решение для orsofey-scenarist

### Основная западная идея

**Название:** «Короткие логи ≠ дешёвый агент: мой тест полной задачи».
**Крючок:** сжатый ответ привёл к recovery и новым turns, но итог определяется фактическим fixture.
**Петля:** три политики сравниваются по output bytes, recovery, model calls, tokens, времени и принятому результату.
**Файлы:** `scenariy-24-full-task-compression-cost.{json,docx}`, `scenariy-24-suflyor.txt`.

### Запасная идея

**Название:** «Агент нашёл непокрытую ветку: что fuzzing делает после первого harness».
**Условие:** toy parser, disposable environment, короткий budget и человеческая triage.

### Основная новость

**Название:** «Почему coding-агенту нужен runtime, а не ещё один prompt».
**Крючок:** async run возвращает результат по контракту, включая честный failure.
**Петля:** create → sandbox → status → Structured Outputs → artifact без дубликата.
**Файлы:** `scenariy-25-agent-runtime-structured-output.{json,docx}`, `scenariy-25-suflyor.txt`.

### Запасная новость

**Название:** «Статус задачи теперь понимает и человек, и агент».
**Условие:** toy issues и board; не менять реальные репозитории и статусы внешних сервисов.

## Источники

1. [GitHub — Cost efficient AI coding](https://github.blog/ai-and-ml/github-copilot/how-we-make-ai-coding-more-cost-efficient-without-sacrificing-task-quality/) — 02.09.2026.
2. [RTK — Documentation](https://www.rtk-ai.app/docs) — bytes, input tokens и ограничения savings.
3. [GitHub Security Lab — AI-powered fuzzing](https://github.blog/security/application-security/ai-powered-fuzzing-with-the-github-security-lab-taskflow-agent/) — 24.09.2026.
4. [Seclab Taskflows Fuzzing — Security warning](https://github.com/GitHubSecurityLab/seclab-taskflows-fuzzing) — требования disposable environment.
5. [OpenAI — iFood Remote Agents Platform](https://openai.com/business/customer-stories/ifood) — 24.11.2026, только один источник для масштабных цифр.
6. [GitHub — Issue statuses and repository boards](https://github.blog/changelog/2026-11-23-issue-statuses-and-repository-boards-are-in-public-preview) — 23.11.2026.
7. [Хабр — CLI против MCP: стоимость интерфейса](https://habr.com/ru/companies/otus/articles/1104712/) — 13.11.2026.
8. [Хабр — Governed Agent Runtime](https://habr.com/ru/articles/1105178/) — 08.11.2026.
