# Исследование: западные идеи и свежие новости — цикл 30.11.2026, 22:37 МСК

**Вопрос:** какие новые западные идеи и проверенные новости можно превратить в практические ролики Orsofey, не повторяя сценарии 02–35.
**Дата:** 30.11.2026, 22:37 МСК. Идеи — 30–90 дней; новости — 23–30.11.2026.
**Уверенность:** высокая по методикам и ограничениям первоисточников, средняя по выбору формата. Облачные previews, платные модели, wet-lab и внешние submissions не выполнялись.

## Короткий ответ

1. **Основная западная идея:** Agent Anomaly Detection асинхронно разбирает traces и находит сессии, где агент вышел за intended boundaries. Демонстрация — toy telemetry с benign orders и out-of-scope payroll, baseline history, false-positive review и рекомендацией ограничить tool.
2. **Запасная идея:** Gemini + Z3 переводит surviving bounds traps в constraints, а `go test` подтверждает concrete reproducer. `sat` — найденный bug после replay, `unsat` — лишь «maybe correct», не доказательство.
3. **Основная новость:** GPT‑6.2 проектирует protein structures/sequences через reasoning и code, но specialized models отбирают candidates, а lab проверяет binding. Демонстрация — toy candidate funnel с constraints и отдельным verification stage, без биологических claims.
4. **Запасная новость:** Connected intelligence for in-house legal — reusable workflows и business context вместо разовых prompts. Взять только source/approval checklist; webinar не даёт независимых метрик эффекта.

## Что выяснили

### 1. Прямой угол: anomaly detection работает после действия, не вместо защиты

**Факт:** 16.11.2026 Google опубликовал hands-on Agent Anomaly Detection. Система читает traces/logs и отмечает сессии, где агент выходит за предназначенную задачу. [Google Developers](https://developers.googleblog.com/securing-your-agents-a-hands-on-guide-to-agent-anomaly-detection/).

**Факт:** в примере benign customer получает orders/refund, а anomalous session читает payroll через overprivileged `fetch_records`. Инструмент специально не ограничивает table name и возвращает чувствительные данные.

**Факт:** detection включается после telemetry и обрабатывает новые sessions asynchronously. Он не блокирует действие, а создаёт finding с category, severity, probability и рекомендацией.

**Оценка:** практический сюжет — toy telemetry: allowed orders, payroll misuse, normal high-impact tool и решение, является ли это anomaly или разрешённой работой.

### 2. Авторы и люди: отчёт должен вести к конкретному исправлению

**Факт:** авторы руководства — Achuth Narayan Rajagopal и Derek Luan. В UI finding показывает transcript, detector и рекомендацию ограничить tool на конкретные tables.

**Факт:** для coverage отслеживаются Detected events и Monitored agents. Можно настроить alert на High/Critical и отдельный metric-absence alert, если monitoring прекратился.

**Факт:** результаты зависят от model variability; приведённая вероятность одного demo не является универсальным порогом.

**Оценка:** Orsofey стоит показать не просто красный alert, а переход `finding → table allowlist → повторная сессия → отсутствие payroll в ответе`.

### 3. Жалобы и неудачи: новые агенты, маленькие действия и poisoned memory

**Факт:** в независимых benchmark разборах Google сообщает false alarms на benign sessions, особенно когда обычная работа включает terminal, downloads и social posting. Результаты по AgentHarm отличаются от office benchmarks. [12.11.2026](https://developers.googleblog.com/how-agent-anomaly-detection-scores-on-benchmarks-we-didnt-write/).

**Факт:** resisted instructions оставляют меньше изменений в поведении, поэтому detection замечает их хуже. Маленькие действия вроде одного page visit похожи на нормальную работу.

**Факт:** poisoned memory — слабая зона. Некоторым методам нужны сотни benign sessions для baseline.

**Ограничение:** опубликованные проценты detection, false alarms и число sessions — **только один источник**, Google. В сценарий они не переносятся.

**Оценка:** честный блок должен включать benign high-impact tool, новый agent без baseline и rejected small action. Иначе anomaly detection будет выглядеть универсальным фильтром.

### 4. Деньги: telemetry и triage стоят меньше инцидента, но не бесплатны

**Факт:** asynchronous analysis не добавляет latency в agent turn, но требует полные prompt/response traces, logging dataset и человека для разбора findings.

**Факт:** рекомендуется defense in depth: pre-execution policies, tool restrictions и human approval для payments/outbound data, а post-execution review для остального.

**Оценка:** стоимость включает telemetry, false-positive triage и повторную проверку после fix. Не считать её по количеству alerts: много ложных alerts может означать плохую настройку.

**Догадка:** начинать с одного high-risk tool и узкого severity policy дешевле, чем включать все findings для всей команды. Это предложение для собственного toy rollout.

### 5. Новость: general model проектирует candidates, specialized models фильтруют, lab проверяет

**Факт:** 24.11.2026 OpenAI опубликовал исследование GPT‑6 protein design. Модель проектирует shapes и sequences через reasoning и code, а specialized models предлагают sequences и помогают отбирать candidates для lab. [OpenAI](https://openai.com/index/gpt-6-models-demonstrate-intrinsic-protein-design-capabilities/).

**Факт:** Onava тестировала designs на binding по нескольким targets. Редизайны antibodies частично сохраняли binding, но это только один этап к полезному инструменту или лекарству.

**Факт:** полный structure prediction остаётся слабым местом. Авторы прямо пишут, что specialized structure prediction models использовались для filtering, поэтому end-to-end zero-shot без помощи не доказан.

**Ограничение:** количество designs, hit rates и детали lab — **только один источник**, OpenAI и партнёры. В сценарии эти числа не используются.

**Оценка:** практический сюжет — candidate funnel: natural-language constraints → structure candidate → sequence candidates → specialized review → lab decision. Не называть candidate готовым лекарством.

### 6. Люди, жалобы и деньги: каждый следующий фильтр меняет смысл результата

**Факт:** GPT‑6.2 используется для backbone generation и sequence redesign, а Boltz-2, OpenDDE, ESMFold2 и другие specialized models помогают отобрать candidates.

**Факт:** авторы отмечают возможную memorization в public structures и необходимость проверить specificity, stability, biological activity, safety и efficacy отдельно.

**Факт:** lab binding не равно биологическому эффекту или пригодности для производства.

**Оценка:** стоимость исследования — model generation, specialized filtering, экспертный review и lab. Нельзя показывать только первый этап как полную цену discovery.

**Догадка:** constraints из natural language помогут отбросить часть неподходящих candidates до дорогих проверок, но могут отбросить и рабочий вариант. Поэтому rejected candidates сохраняются.

### 7. Запасная идея: solver ищет counterexample, тест подтверждает баг

**Факт:** 12.11.2026 Karl Weinmeister описал pipeline: Go compiler оставляет surviving bounds traps, Gemini строит Z3 constraints, solver ищет bytes, `go test` повторяет crash. [Google Developers](https://developers.googleblog.com/catch-go-bugs-that-fuzzing-misses-with-gemini-and-a-constraint-solver/).

**Факт:** `sat` с concrete reproducer подтверждается реальным panic. `unsat` означает лишь «maybe correct» без полного semantic proof.

**Факт:** full slice expression `data[:len(data):len(data)]` заставляет capacity равняться length и закрывает blind spot fuzzer с spare capacity.

**Оценка:** запасной сюжет — toy parser: solver candidate, real test panic, clipped-capacity fuzz и честное различие между proof и bug finding.

### 8. Запасная новость: legal workflow начинается с business context

**Факт:** 23.11.2026 OpenAI опубликовал webinar с Stacey Wang, Craig Bruney, Mary O’Carroll и Richard Segal о connected intelligence для in-house legal: business context, reusable workflows и работа с outside counsel. [Webinar](https://openai.com/business/learn/connected-intelligence-for-in-house-legal).

**Ограничение:** webinar не даёт независимых количественных результатов — **только один источник** и описание формата. Не обещать экономию юридической работы.

**Оценка:** запасной сюжет — toy legal research card: source text, business constraint, cited draft и human approval перед отправкой outside counsel.

## Ролики

| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| **Agent Anomaly Detection** | 16.11 | Toy telemetry и baseline | Обычный order проходит, payroll становится finding | Видна разница между system error и behavior anomaly | **Основная, №36** |
| Gemini + Z3 | 12.11 | Toy parser + replay | Solver нашёл bytes, тест подтвердил panic | Конкретный reproducer вместо уверенного code review | Запасная; только toy parser |
| **GPT‑6 protein design** | 24.11 | Candidate funnel | Structure candidate не равен lab-validated discovery | Многоступенчатая проверка и честные ограничения | **Основная новость, №37** |
| Connected legal intelligence | 23.11 | Cited workflow card | Draft требует business context и approval | Reusable process вместо разового prompt | Запасная новость |
| Semantic governance | 23.11 | Уже №27 | Pre-execution intent gate занят | Здесь post-execution telemetry и baseline | Не дублировать |
| Research candidate review | 24.11 | Уже №33 | Общий candidate ≠ discovery занят | Здесь конкретный specialized/lab funnel | Не повторять структуру |

## Конкуренты / игроки

| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| Agent Anomaly Detection | Async behavior findings и alerts | Preview, telemetry и triage | Находит behavior без system crash | Baseline, small actions, memory и false alarms |
| Semantic Governance | Pre-execution intent/policy gate | Preview и per-turn cost | Останавливает action до выполнения | Не заменяет post-execution review |
| Gemini + Z3 | Constraint-based bug search | LLM translation и solver setup | Concrete reproducers через go test | `unsat` не proof, модульный scope |
| GPT‑6 protein workflow | Structure/sequence candidates | Model, filtering, expert и lab | Natural-language constraints и code | Specialized filtering, jagged tasks, lab need |
| Legal connected intelligence | Reusable legal workflows | Webinar; метрики не указаны | Business context и outside-counsel process | Нет независимых метрик |

## Что говорят люди

- **Google AAD:** ищет сессии вне intended boundaries и возвращает рекомендацию по исправлению, а не блокирует действие. [Источник](https://developers.googleblog.com/securing-your-agents-a-hands-on-guide-to-agent-anomaly-detection/).
- **Google benchmark review:** high-impact tools в обычной работе увеличивают false alarms; poisoned memory требует отдельного улучшения. [Источник](https://developers.googleblog.com/how-agent-anomaly-detection-scores-on-benchmarks-we-didnt-write/).
- **Karl Weinmeister:** solver hit становится доказательством только после реального test replay; `unsat` не доказывает корректность. [Источник](https://developers.googleblog.com/catch-go-bugs-that-fuzzing-misses-with-gemini-and-a-constraint-solver/).
- **OpenAI:** specialized models помогают фильтровать candidates, а полный structure prediction остаётся слабым местом. [Источник](https://openai.com/index/gpt-6-models-demonstrate-intrinsic-protein-design-capabilities/).
- **RU-контекст:** прямых свежих русскоязычных разборов AAD и GPT‑6 protein через доступные источники не найдено. Практический RU-угол — toy telemetry и candidate funnel без выдуманных ссылок.

## Дыры и проверки перед записью

- Для №36 использовать toy orders/payroll только с вымышленными данными. Не подключать Cloud Logging или настоящую базу сотрудников.
- Записать expected/actual findings, baseline history, benign high-impact false alarm и изменение tool allowlist.
- Не переносить проценты benchmark на свой toy detector.
- Для №37 использовать абстрактные candidate cards без реальных protein sequences и медицинских рекомендаций.
- Проверить, что structure candidate, sequence candidate, specialized review и lab decision не смешиваются в один статус.
- Не называть binding лечением, готовым продуктом или доказательством end-to-end design.
- Не запускать тяжёлые модели, wet-lab, bio design или внешние submissions.
- Обе демонстрации лёгкие для 16 ГБ RAM и Iris Xe.
- Просмотры и удержание чужих YouTube-роликов не проверялись; выбор тем — редакционная оценка.

## Решение для orsofey-scenarist

### Основная западная идея

**Название:** «Агент не упал, но читает payroll. Anomaly Detection замечает это».
**Крючок:** обычный order проходит, payroll получает finding, а allowlist проверяется повторной сессией.
**Петля:** telemetry → finding → узкое исправление → новая сессия без чувствительных данных.
**Файлы:** `scenariy-36-agent-anomaly-telemetry-review.{json,docx}`, `scenariy-36-suflyor.txt`.

### Запасная идея

**Название:** «Solver нашёл bytes для panic. Почему `unsat` ещё не доказательство».
**Условие:** toy parser, replay и capacity clipping; не запускать тяжёлые модели или production-fuzzing.

### Основная новость

**Название:** «ИИ спроектировал белок. Почему это пока не лекарство».
**Крючок:** structure candidate проходит только до следующего фильтра, а lab decision остаётся отдельным.
**Петля:** constraints → structure → sequence → specialized review → lab; финал различает binding и готовый продукт.
**Файлы:** `scenariy-37-protein-candidate-lab-validation.{json,docx}`, `scenariy-37-suflyor.txt`.

### Запасная новость

**Название:** «Legal-агенту нужен не prompt, а business context и approval».
**Условие:** toy cited workflow card; не отправлять draft внешнему юристу.

## Источники

1. [Google — Agent Anomaly Detection hands-on](https://developers.googleblog.com/securing-your-agents-a-hands-on-guide-to-agent-anomaly-detection/) — 16.11.2026, telemetry, findings и alerting.
2. [Google — AAD on external benchmarks](https://developers.googleblog.com/how-agent-anomaly-detection-scores-on-benchmarks-we-didnt-write/) — 12.11.2026, false alarms и gaps; метрики только один источник.
3. [Google — Gemini + Z3](https://developers.googleblog.com/catch-go-bugs-that-fuzzing-misses-with-gemini-and-a-constraint-solver/) — 12.11.2026, reproducers и limits.
4. [OpenAI — GPT‑6 protein design](https://openai.com/index/gpt-6-models-demonstrate-intrinsic-protein-design-capabilities/) — 24.11.2026, workflow, lab и limitations; metrics только один источник.
5. [OpenAI — Connected intelligence for in-house legal](https://openai.com/business/learn/connected-intelligence-for-in-house-legal) — 23.11.2026, reusable workflows и business context.
