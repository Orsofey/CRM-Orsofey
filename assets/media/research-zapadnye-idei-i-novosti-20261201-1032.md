# Исследование: западные идеи и свежие новости — цикл 01.12.2026, 10:32 МСК

**Вопрос:** какие новые западные идеи и проверенные новости можно превратить в практические ролики Orsofey, не повторяя сценарии 02–37.
**Дата:** 01.12.2026, 10:32 МСК. Идеи — 30–90 дней; новости — 24.11–01.12.2026.
**Уверенность:** высокая по архитектуре и ограничениям первоисточников, средняя по выбору формата. GKE, TPU, платные модели и production-запуски не выполнялись.

## Короткий ответ

1. **Основная западная идея:** agent sessions нужно парковать между prompts, сохраняя session state, а не держать worker всё время. Демонстрация — toy session ledger: active/parked/resumed, warm pool, idle timeout и отказ при переполнении.
2. **Запасная идея:** Gemini + Z3 проверяет surviving bounds traps, а `go test` подтверждает reproducer. Это способ найти конкретный баг, а не доказать отсутствие всех ошибок.
3. **Основная новость:** Ironwood показывает, что масштабирование MoE упирается не только в FLOPs: sharding, communication, per-device batch и FP8 collectives меняют результат. Демонстрация — toy roofline/GA scheduler без запуска модели и с явной оговоркой о TPU-инфраструктуре.
4. **Запасная новость:** OpenAI предлагает evolving capability limits и safeguards перед преодолением порогов. Практический RU-угол — capability evidence checklist, а не косметическая «кнопка безопасности».

## Что выяснили

### 1. Прямой угол: session живёт дольше рабочего процесса

**Факт:** 16.11.2026 Google описал различие web request и agent session. Workspace сохраняет memory/files между prompts, но работает только часть времени. [Google Developers](https://developers.googleblog.com/agents-are-sessions-not-requests-size-gke-node-pools-for-ai-agent-sessions/).

**Факт:** `SuspendActor` сохраняет idle actor в object storage и освобождает worker. Следующий request восстанавливает actor на warm worker. Session остаётся открытой, а compute возвращается по необходимости.

**Факт:** Agent Substrate не suspends idle actor автоматически. Harness или service обязан вызвать suspend после idle timeout. Пока он этого не сделал, idle actor продолжает занимать worker.

**Оценка:** демонстрация — session ledger с явными состояниями `active → parked → resumed`, а не обычный HTTP autoscaler. Проверить файлы, process state, pool capacity и late prompt.

### 2. Авторы и люди: prompt rate определяет архитектуру

**Факт:** авторы — Drake Williams и Ivan Nardini. Они рекомендуют сначала измерить prompt rate из gateway logs и самый загруженный час, а не усреднять трафик.

**Факт:** production trace-исследование также различает короткую agent turnaround и длинные user idle periods. Оно предлагает использовать predicted idle time для offloading. [arXiv](https://arxiv.org/abs/2608.00101).

**Факт:** one Pod per session и parking имеют разные границы полезности. При частых prompts worker остаётся занятым, поэтому parking выгоден не всегда. При редких prompts простой worker доминирует в счёте.

**Оценка:** в сценарии сравниваются две toy нагрузки без переноса чужих thresholds. Решение зависит от measured active time, а не от моды на scale-to-zero.

### 3. Жалобы и неудачи: resume и pool overflow ломают красивую экономию

**Факт:** AX сегодня требует volume snapshot: files восстанавливаются, а agent processes запускаются заново. Значит, memory process state не всегда сохраняется так же, как workspace.

**Факт:** если idle actors занимают все workers, новый actor ждёт ограниченное время и затем получает HTTP 503. Размер warm pool и timeout определяют частоту отказов.

**Факт:** CPU overcommit меняет сравнение. Pods с меньшим request упаковываются плотнее, но соседи замедляются во время builds/tests. Сравнивать нужно одинаковую CPU guarantee.

**Оценка:** честный тест должен показать full-pool failure, late prompt, resume error и разницу между saved files и fresh process. Иначе parking выглядит безопаснее, чем есть.

### 4. Деньги: платить за working time, а не за открытую сессию

**Факт:** в статье parking сравнивается по monthly node bill, control plane отдельно. Pool после hours предлагается выключать scheduled job: круглосуточный warm pool может съесть экономию.

**Ограничение:** конкретные node counts, цены, savings и thresholds — **только один источник**, cost model Google. Они не переносятся на Orsofey и не подставляются как фактический счёт.

**Оценка:** своя формула — active workers, control plane, idle timeout, resume failures, storage и performance loss от overcommit. Не считать только количество parked sessions.

**Догадка:** для локального AI Agent с несколькими пользователями session parking полезен только при длинных паузах. Сначала нужен недельный prompt log, а не Kubernetes.

### 5. Новость: MoE scaling — это распределение работы и коммуникации

**Факт:** 30.11.2026 Google опубликовал benchmark DeepSeek-V3 на Ironwood с FSDP+EP. Expert Parallelism сокращает weight traffic и сохраняет expert matmuls compute-bound. [Google Developers](https://developers.googleblog.com/benchmarking-moe-training-on-ironwood-part-1-scaling-to-8k-chips/).

**Факт:** gradient accumulation сохраняет global batch, пока позволяет GA. Когда GA исчерпан, per-device batch уменьшается, и коммуникацию сложнее скрыть за меньшим compute.

**Факт:** FP8 даёт выигрыш не только через matmuls: quantized collectives уменьшают передаваемые байты. Static scales убирают reduction, но требуют калибровки для стабильности.

**Ограничение:** опубликованные timing, throughput, EMFU и scaling efficiencies — **только один источник**, Google. Они не переносятся на Iris Xe или другие кластеры.

**Оценка:** практический сюжет — toy roofline: одинаковый global batch, разные PBS/GA, exposed collective и выбор между larger PBS и меньшим device count. Никакого обучения.

### 6. Люди, жалобы и деньги: оптимизация начинается с профиля, не с FP8

**Факт:** команда сначала делает roofline analysis, затем выбирает самый большой gap и измеряет повторно. Kernel, sort, rematerialization и warm-up оптимизируются отдельно.

**Факт:** dropless fallback ограничивает buffer, но overflow обработка стоит ресурсы. Выбор зависит от частоты overflow, а не только HBM.

**Факт:** первый шаг может быть намного медленнее steady state из-за data layout и compilation. Поэтому dataset shards и synthetic warm-up влияют на time-to-train.

**Оценка:** Orsofey стоит показать одну таблицу `measured → bottleneck → change → recheck`, а не обещать FP8 как универсальное ускорение.

**Догадка:** сначала largest PBS и измерение collectives дадут больше, чем поспешная quantization. Это проверяется на собственном workload, не на Intel Iris Xe.

### 7. Запасная идея: solver counterexample вместо доверия к review

**Факт:** 12.11.2026 Karl Weinmeister описал Gemini + Z3 для Go bounds bugs. Solver ищет concrete bytes, `go test` подтверждает crash. [Google Developers](https://developers.googleblog.com/catch-go-bugs-that-fuzzing-misses-with-gemini-and-a-constraint-solver/).

**Факт:** `sat` с replay подтверждает баг, `unsat` — только «maybe correct». Spare slice capacity может скрывать overrun, поэтому полезен `data[:len(data):len(data)]`.

**Оценка:** запасной сюжет — toy parser и три исхода: solver sat, replay panic, clipped-capacity fuzz. Не называть `unsat` доказательством отсутствия ошибок.

### 8. Запасная новость: capability threshold требует доказательства safeguards

**Факт:** 30.11.2026 OpenAI опубликовал два предложения: evolving limits относительно людей и обязательные safeguards перед преодолением capability thresholds. [OpenAI](https://openai.com/index/people-must-remain-in-control-of-the-future/).

**Факт:** предлагается сфокусировать первый threshold на monitorability и использовать perplexity вместе с другими evaluations. Это предложение подхода, а не готовый общий стандарт.

**Оценка:** запасной сюжет — evidence checklist: capability signal, monitor coverage, incident procedure, human stop и повторная оценка перед расширением прав агента.

## Ролики

| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| **Agent session parking** | 16.11 | Toy session ledger | Session открыта, worker освобождён | Видна разница между state и compute | **Основная, №38** |
| Gemini + Z3 | 12.11 | Toy parser | Concrete bytes вызывают panic | Воспроизводимый баг вместо уверенного review | Запасная; только toy parser |
| **Ironwood MoE scaling** | 30.11 | Toy PBS/GA roofline | Больше chips не ускоряет задачу линейно | Видна цена communication и малого batch | **Основная новость, №39** |
| Capability safeguards | 30.11 | Evidence checklist | Новый уровень capabilities требует новых safeguards | Governance через измеримые проверки | Запасная новость |
| Agent runtime/cost | 18–24.11 | Уже №18, №25 | Общий runtime и budget cap заняты | Здесь только idle parking | Не дублировать |
| LLM benchmarks | 18.11 | Уже №21 | PP/TG и Iris Xe уже разобраны | Ironwood только как другая инфраструктура | Не запускать локально |

## Конкуренты / игроки

| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| Agent Substrate / AX | Park/resume sessions на Kubernetes | Workers, control plane, storage | Сохраняет session, освобождает compute | Timeout, pool overflow, process reset |
| One Pod per session | Постоянный isolated runtime | Постоянная оплата узла | Простое состояние без resume | Платит за ожидание |
| Ironwood / MaxText | FSDP+EP и FP8 training | Большая TPU-инфраструктура | Sharding, collectives, kernels и reproducible recipes | Маленький PBS и exposed communication |
| Gemini + Z3 | Constraint-based bug finding | LLM translation и solver setup | Concrete panic reproducers | `unsat` не proof и модульный scope |
| Capability safeguards | Evolving limits и evidence | Зависит от реализации | Monitorability перед расширением | Нет готового общего стандарта |

## Что говорят люди

- **Google:** размер warm pool должен зависеть от sessions holding worker, а не открытых sessions. [Источник](https://developers.googleblog.com/agents-are-sessions-not-requests-size-gke-node-pools-for-ai-agent-sessions/).
- **Production trace study:** idle time между turns можно предсказывать и использовать для offloading. [Источник](https://arxiv.org/abs/2608.00101).
- **Google Ironwood:** после исчерпания GA маленький per-device batch мешает спрятать communication. [Источник](https://developers.googleblog.com/benchmarking-moe-training-on-ironwood-part-1-scaling-to-8k-chips/).
- **OpenAI:** дальнейшее повышение capabilities должно требовать доказанных safeguards и monitorability. [Источник](https://openai.com/index/people-must-remain-in-control-of-the-future/).
- **RU-контекст:** прямых свежих русскоязычных разборов parking и Ironwood через доступные источники не найдено. Практический RU-угол — toy session ledger и roofline без кластера.

## Дыры и проверки перед записью

- Для №38 использовать toy workers и session files. Не устанавливать Kubernetes и не менять production.
- Проверить idle timeout, park/resume, process restart, full-pool 503, duplicate resume и state after failure.
- Не переносить node costs и prompt thresholds: cost model только один источник.
- Для №39 использовать toy arithmetic PBS/GA и communication estimates. Не запускать DeepSeek или тяжёлые модели.
- Все настоящие TPU-запуски относятся к другой инфраструктуре; на 16 ГБ RAM и Iris Xe не предлагать их.
- Не переносить timing и efficiency Google на другие кластеры.
- Не делать медицинских, биологических или superintelligence-выводов вне технического scope.
- Просмотры и удержание чужих YouTube-роликов не проверялись; выбор тем — редакционная оценка.

## Решение для orsofey-scenarist

### Основная западная идея

**Название:** «Агент ждёт пользователя. Почему worker всё равно занят».
**Крючок:** session остаётся открытой, а worker освобождается после idle timeout; затем late prompt проходит resume.
**Петля:** active → parked → resumed → проверка pool overflow и состояния.
**Файлы:** `scenariy-38-agent-session-parking.{json,docx}`, `scenariy-38-suflyor.txt`.

### Запасная идея

**Название:** «Solver нашёл bytes для panic. Почему `unsat` ещё не доказательство».
**Условие:** toy parser, replay и capacity clipping; тяжёлые модели не запускать.

### Основная новость

**Название:** «Больше чипов не всегда быстрее: где MoE теряет масштаб».
**Крючок:** toy scheduler показывает GA исчерпан, batch уменьшается, а collective остаётся exposed.
**Петля:** global batch → PBS/GA → collectives → FP8 decision → повторный profile.
**Файлы:** `scenariy-39-moe-scaling-communication-cost.{json,docx}`, `scenariy-39-suflyor.txt`.

### Запасная новость

**Название:** «Прежде чем усилить агента: какие safeguards доказать».
**Условие:** capability evidence checklist без философских обещаний и внешних actions.

## Источники

1. [Google — Agents are sessions, not requests](https://developers.googleblog.com/agents-are-sessions-not-requests-size-gke-node-pools-for-ai-agent-sessions/) — 16.11.2026, parking и cost model; numbers только один источник.
2. [arXiv — Agentic Coding in the Wild](https://arxiv.org/abs/2608.00101) — production traces, idle periods и offloading.
3. [Google — Ironwood MoE benchmark](https://developers.googleblog.com/benchmarking-moe-training-on-ironwood-part-1-scaling-to-8k-chips/) — 30.11.2026, FSDP+EP, FP8 и scaling; metrics только один источник.
4. [MaxText — DeepSeek-V3 TPU7x recipes](https://github.com/AI-Hypercomputer/maxtext/tree/32eb86f05e50557f844c18433c9bcf44a47cf8ce/benchmarks/deepseek3_671b_tpu7x) — reproducible configs и dry-run option.
5. [Google — Gemini + Z3](https://developers.googleblog.com/catch-go-bugs-that-fuzzing-misses-with-gemini-and-a-constraint-solver/) — 12.11.2026, concrete reproducers и limitations.
6. [OpenAI — People must remain in control](https://openai.com/index/people-must-remain-in-control-of-the-future/) — 30.11.2026, capability thresholds и monitorability.
