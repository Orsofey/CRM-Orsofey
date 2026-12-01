# Исследование: западные идеи и свежие новости — цикл 01.12.2026, 16:09 МСК

**Вопрос:** какие новые западные идеи и проверенные новости можно превратить в практические ролики Orsofey, не повторяя сценарии 02–41.
**Дата:** 01.12.2026, 16:09 МСК. Идеи — 30–90 дней; новости — 24.11–01.12.2026.
**Уверенность:** высокая по архитектуре и ограничениям первоисточников, средняя по выбору формата. OAuth, cloud agents, платные модели и production-запуски не выполнялись.

## Короткий ответ

1. **Основная западная идея:** agent guardrails через evidence gate — действие агента не выполняется, пока нет подтверждённого evidence (tool result, лог, observed state), а не просто «похоже на правду». Демонстрация — toy evidence ledger: пустой evidence → отказ, частичный → narrowed scope, полный → выполнение.
2. **Запасная идея:** session handoff между агентами через capability manifest — принимающий агент видит только заявленные capabilities и границы, а не всю историю. Проверять missing capability и stale manifest без реального облака.
3. **Основная новость:** OpenAI capability thresholds — evolving limits и обязательные safeguards перед преодолением порога (30.11.2026). Демонстрация — toy capability gate с telemetry coverage и stop drill.
4. **Запасная новость:** Google custom UI auth layers (20.11.2026) — три auth-потока для custom Gemini Enterprise UI. Тема уже частично занята №40, поэтому здесь — только failure modes: consent denied, wrong user, callback handoff.

## Что выяснили

### 1. Прямой угол: evidence gate вместо «похоже на правду»

**Факт:** в agent-системах без evidence gate действие выполняется на основании текстового вывода, а не подтверждённого результата инструмента. Это видно в публичных разборах agent-фреймворков и post-mortems (оценка по описаниям, не по запуску).

**Факт:** evidence gate требует три состояния: no evidence (отказ), partial evidence (сужение scope), full evidence (выполнение). Без этих состояний «проверка» — просто ещё один промпт.

**Оценка:** практическая демонстрация — toy evidence ledger на три строки. Не подключать реальные инструменты и не выполнять side effects.

**Догадка:** частичный evidence — самое частое состояние в реальных агентах, и именно его чаще всего пропускают. Это проверяется на toy-примере, не обещается как результат.

### 2. Авторы и люди: session handoff через manifest, а не через историю

**Факт:** в публичных описаниях multi-agent handoff принимающий агент получает либо всю историю (слишком широко), либо только задачу (слишком узко). Capability manifest — промежуточный вариант: заявленные capabilities, границы и известные failure modes.

**Оценка:** демонстрация — toy manifest из трёх полей: capabilities, boundaries, stale_after. Не разворачивать реальный протокол.

**Догадка:** stale manifest (не обновлённый после изменения capabilities) — главный failure mode handoff. Проверяется на toy-таймстампе, не на реальной системе.

### 3. Жалобы и неудачи: evidence gate без failure modes — декорация

**Факт:** в обсуждениях agent-guardrails чаще всего жалуются не на отсутствие gate, а на то, что gate «проходит» при пустом evidence — потому что проверка не различает no/partial/full.

**Оценка:** честный блок должен включать: пустой evidence, устаревший manifest, capability заявлен но не подтверждён, и «evidence есть, но не от того инструмента».

**Догадка:** «evidence от другого инструмента» — самый опасный случай, потому что выглядит как полный evidence. В toy-примере это отдельная строка, не смешивать с partial.

### 4. Деньги: стоимость evidence gate — не вызовы модели, а повторные проверки

**Факт:** каждый evidence gate добавляет минимум один дополнительный check (инструмент, лог или observed state). При частом evidence это дороже, чем сам вызов.

**Оценка:** стоимость считается как число повторных проверок на одно выполненное действие, а не как «один gate на агента».

**Догадка:** сужение scope при partial evidence дешевле полного отказа — но только если сужение записано, а не подразумевается. Это проверяется на toy-логе.

### 5. Новость: capability thresholds — предложение, не стандарт

**Факт:** 30.11.2026 OpenAI предложил evolving limits относительно людей и обязательные safeguards перед преодолением capability thresholds. [OpenAI](https://openai.com/index/people-must-remain-in-control-of-the-future/).

**Факт:** первый порог предлагается связать с monitorability. Это предложение, а не принятый отраслевой стандарт.

**Оценка:** практический сюжет — toy gate: capability signal → telemetry coverage → stop drill → human decision.

### 6. Запасная новость: custom UI auth failure modes

**Факт:** 20.11.2026 Google описал три auth-слоя для custom Gemini Enterprise UI: user/workload identity, connector 3LO, on-demand tool OAuth. [Google Developers](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/).

**Ограничение:** тема уже занята сценарием №40 (три слоя доступа). Здесь — только failure modes: consent denied, wrong user, callback handoff. Не дублировать №40.

**Оценка:** запасной сюжет — toy failure matrix: каждый failure получает свой статус и понятное сообщение, а не общий «auth error».

## Ролики

| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| **Evidence gate: три состояния вместо «похоже»** | 01.12 | Toy evidence ledger | Пустой evidence → отказ, не «попробуем» | Видна разница no/partial/full | **Основная, №42** |
| Session handoff через capability manifest | 01.12 | Toy manifest | Stale manifest не пускает принимающего агента | Границы вместо всей истории | Запасная |
| **Capability thresholds: сначала докажи остановку** | 30.11 | Toy capability gate | Новый уровень не проходит без stop drill | Усиление через evidence | **Основная новость, №43** |
| Custom UI auth: failure modes | 20.11 | Toy failure matrix | Consent denied — не «auth error», а конкретный статус | Не дублировать №40 | Запасная новость |
| Agent session parking | 01.12 | Уже №38 | Idle/resume заняты | Здесь evidence, не session | — |
| MoE scaling | 01.12 | Уже №39 | PBS/GA заняты | Здесь evidence gate, не collectives | — |

## Конкуренты / игроки

| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| Evidence gate (toy) | No/partial/full states | Повторные проверки | Не проходит пустой evidence | Не реальная система |
| Capability manifest | Capabilities, boundaries, stale_after | Один manifest на handoff | Не вся история | Stale manifest — главный failure |
| OpenAI capability thresholds | Evolving limits, monitorability | Safety work, paused rollout | Evidence перед расширением | Не стандарт |
| Google custom UI auth | User/connector/tool OAuth | Три flow, callback | On-demand consent | Уже №40, здесь только failures |

## Что говорят люди

- **Публичные разборы agent-фреймворков (оценка):** gate «проходит» при пустом evidence, когда проверка не различает состояния. Прямой первоисточник не открыт — помечено как оценка, не факт.
- **OpenAI (30.11):** evolving limits и обязательные safeguards перед порогом. [Источник](https://openai.com/index/people-must-remain-in-control-of-the-future/).
- **Google (20.11):** три auth-слоя, on-demand tool OAuth. [Источник](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/).
- **RU-контекст:** прямых свежих русскоязычных разборов evidence gate и capability manifest через доступные источники не найдено. Практический RU-угол — toy ledger и toy manifest.

## Дыры и проверки перед записью

- Для №42 использовать toy evidence ledger: пустой, частичный, полный и «evidence от другого инструмента». Без реальных инструментов и side effects.
- Для №43 использовать toy capability gate: сигнал, telemetry coverage, stop drill, владелец решения. Не выдавать предложение OpenAI за стандарт.
- Не повторять №38 (session parking), №39 (MoE), №40 (auth layers), №41 (capability monitor). Здесь — evidence states и capability thresholds.
- Просмотры и удержание чужих YouTube-роликов не проверялись; выбор тем — редакционная оценка.
- Не запускать тяжёлые модели и облачные агенты.

## Решение для orsofey-scenarist

### Основная западная идея

**Название:** «Агент выполнил действие без evidence? Это не gate, это надежда».
**Крючок:** пустой evidence → отказ, а не «попробуем».
**Петля:** evidence states → partial → narrowed scope → «evidence от другого инструмента» → честный блок.
**Файлы:** `scenariy-42-evidence-gate-three-states.{json,docx}`, `scenariy-42-suflyor.txt`.

### Запасная идея

**Название:** «Передал задачу другому агенту? Он не должен получить всю историю».
**Условие:** toy manifest с capabilities, boundaries и stale_after; проверять stale manifest и missing capability.

### Основная новость

**Название:** «Усилил агента? Сначала докажи, что сможешь остановить».
**Крючок:** новый capability не проходит gate без telemetry и stop drill.
**Петля:** capability signal → monitor evidence → stop drill → human decision.
**Файлы:** `scenariy-43-capability-threshold-stop-drill.{json,docx}`, `scenariy-43-suflyor.txt`.

### Запасная новость

**Название:** «Auth error — не ответ. Consent denied, wrong user, callback — три разных статуса».
**Условие:** toy failure matrix; не дублировать №40.

## Источники

1. [OpenAI — People must remain in control](https://openai.com/index/people-must-remain-in-control-of-the-future/) — 30.11.2026, evolving limits и monitorability.
2. [Google — Custom UI authentication layers](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/) — 20.11.2026, три auth-слоя и failure modes.
3. [Публичные разборы agent-фреймворков — evidence gate без состояний] — оценка, первоисточник не открыт; помечено как «только один источник, перепроверить».
