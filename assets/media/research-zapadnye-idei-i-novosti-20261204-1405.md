# Исследование: западные идеи и свежие новости — цикл 04.12.2026, 14:05 МСК

**Вопрос:** какие новые западные идеи и проверенные новости можно превратить в практические ролики Orsofey, не повторяя сценарии 02–59.
**Дата:** 04.12.2026, 14:05 МСК. Идеи — 30–90 дней; новости — 27.11–04.12.2026.
**Уверенность:** высокая по архитектуре и ограничениям первоисточников, средняя по выбору формата. OAuth, cloud agents, платные модели и production-запуски не выполнялись.

## Короткий ответ

1. **Основная западная идея:** tool result budget — не «доступ включён», а бюджет на N подтверждённых результатов; исчерпание не вызывает инструмент, а откатывает к дешёвому пути. Проверять на toy budget counter без реальных API.
2. **Запасная идея:** agent action receipt — четыре поля (инструмент, время, вход, результат) и проверка до следующего действия. Демонстрация — toy receipt ledger: пустой, чужой, stale — три разных отказа.
3. **Основная новость:** OpenAI capability thresholds (30.11) — evolving limits и обязательные safeguards перед порогом; monitorability как первый предложенный порог. Сюжет — toy capability gate с telemetry coverage и stop drill (не дублируя №45/№47/№49/№51/№53/№55/№57/№59).
4. **Запасная новость:** Google custom UI auth layers (20.11) — три auth-потока. Тема занята №40, поэтому здесь только receipt-подпись auth-решений: consent denied, wrong user, callback handoff как отдельные статусы.

## Что выяснили

### 1. Прямой угол: budget вместо «доступ включён»

**Факт:** в публичных разборах agent-фреймворков доступ к инструменту часто описывается как «включён/выключен», а не как бюджет подтверждённых результатов. Это оценка по описаниям, не по запуску конкретных систем.

**Факт:** budget-подход отделяет «доступ есть» от «результат подтверждён»: у бюджета есть счётчик, условие исчерпания и путь отката. Без счётчика «доступ включён» — не budget.

**Оценка:** демонстрация — toy budget counter на три строки. Не подключать реальные инструменты и не выполнять side effects.

**Догадка:** самый частый failure — бюджет исчерпан, но откат не записан с причиной. Это отдельная ветка отказа, не «budget error».

### 2. Авторы и люди: откат проверяется до следующего вызова

**Факт:** в описаниях multi-agent handoff принимающий агент часто получает остаток бюджета и сам решает, когда откатываться. Это переносит доверие, а не проверяет его.

**Оценка:** toy порядок — откат проверяется до того, как следующий вызов сможет потратить бюджет. Не после, не «в конце прогона».

**Догадка:** проверка после прогона дешевле, но не останавливает лишний вызов вовремя. Это видно на toy-счётчике, не на реальной системе.

### 3. Жалобы и неудачи: «бюджет исчерпан» выглядит как отказ без причины

**Факт:** в обсуждениях agent-guardrails чаще жалуются не на отсутствие бюджета, а на то, что откат принят, хотя причина не записана. Строка «budget exhausted» есть — и это маскирует ошибку.

**Оценка:** честный блок: исчерпан с причиной, исчерпан без причины, откат без записи. Три разных статуса, не один «budget error».

**Догадка:** откат без записи — самый тихий failure: он не пустой и не чужой, но неотличим от «не вызвался».

### 4. Деньги: стоимость budget — не счётчик, а повторная проверка

**Факт:** каждый budget gate добавляет минимум одну проверку перед вызовом. При частых вызовах это дороже, чем сам вызов инструмента.

**Оценка:** стоимость считается как число проверок на одно выполненное действие, а не как «один budget на агента».

**Догадка:** отклонение без записи дешевле, чем повторный вызов по устаревшему бюджету — но только если отклонение записано с причиной. Иначе «отклонили» и «не проверили» неотличимы.

### 5. Новость: capability thresholds — предложение, не стандарт

**Факт:** 30.11.2026 OpenAI предложил evolving limits относительно людей и обязательные safeguards перед преодолением capability thresholds. [OpenAI](https://openai.com/index/people-must-remain-in-control-of-the-future/).

**Факт:** первый порог предлагается связать с monitorability. Это предложение, а не принятый отраслевой стандарт.

**Оценка:** практический сюжет — toy gate: capability signal → telemetry coverage → stop drill → human decision.

### 6. Запасная новость: auth receipt как отдельный статус

**Факт:** 20.11.2026 Google описал три auth-слоя для custom Gemini Enterprise UI. [Google Developers](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/).

**Ограничение:** тема трёх слоёв уже занята №40. Здесь — только receipt-подпись auth-решений: consent denied, wrong user, callback handoff получают разные статусы, а не общий «auth error».

**Оценка:** запасной сюжет — toy auth receipt matrix: каждый failure — отдельная строка с причиной, временем и следующим шагом.

## Ролики

| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| **Tool result budget: когда инструмент не вызывается** | 04.12 | Toy budget counter | Бюджет исчерпан — инструмент не вызывается | Видна разница «доступ» и «подтверждённый результат» | **Основная, №60** |
| Agent action receipts: три отказа до действия | 04.12 | Toy receipt ledger | Пустой receipt — действие не начинается | Три разных отказа, не один «error» | Запасная |
| **Capability thresholds: сначала докажи остановку** | 30.11 | Toy capability gate | Новый уровень не проходит gate без stop drill | Усиление через evidence | **Основная новость, №61** |
| Auth receipt: consent denied ≠ wrong user | 20.11 | Toy auth receipt matrix | Три статуса вместо «auth error» | Не дублировать №40 | Запасная новость |
| Evidence gate | 01.12 | Уже №42 | No/partial/full заняты | Здесь budget, не evidence states | — |
| Capability monitor | 01.12 | Уже №43 | Stop drill занят | Здесь budget до вызова | — |
| Tool result ledger | 02.12 | Уже №48 | Ledger занят | Здесь budget, не ledger | — |

## Конкуренты / игроки

| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| Tool result budget | N tool results на действие | Бюджет вместо доступа | Откат к дешёвому пути | Не проверяет принадлежность |
| Action receipt ledger | Подписанный receipt до следующего действия | Повторные проверки | Не принимает чужой/stale receipt | Не реальная система |
| OpenAI capability thresholds | Evolving limits, monitorability | Safety work, paused rollout | Evidence перед расширением | Не стандарт |
| Google auth receipt | Статусы consent/wrong user/callback | Три flow + receipt | Разные причины отказа | Уже №40, здесь только receipts |

## Что говорят люди

- **Публичные разборы agent-фреймворков (оценка):** «доступ включён» часто принимается как бюджет, потому что проверка не различает счётчик и условие отката. Прямой первоисточник не открыт — помечено как оценка.
- **OpenAI (30.11):** evolving limits и обязательные safeguards перед порогом. [Источник](https://openai.com/index/people-must-remain-in-control-of-the-future/).
- **Google (20.11):** три auth-слоя, on-demand tool OAuth. [Источник](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/).
- **RU-контекст:** прямых свежих русскоязычных разборов tool result budget и auth receipt через доступные источники не найдено. Практический RU-угол — toy budget counter и toy auth receipt matrix.

## Дыры и проверки перед записью

- Для №60 использовать toy budget counter: исчерпан с причиной, без причины, откат без записи. Без реальных инструментов и side effects.
- Для №61 использовать toy capability gate: сигнал, telemetry coverage, stop drill, владелец решения. Не выдавать предложение OpenAI за стандарт.
- Не повторять №40 (auth layers), №42 (evidence states), №43 (capability monitor), №45/№47/№49/№51/№53/№55/№57/№59 (capability threshold), №48 (tool result ledger), №54 (action receipts), №56/№58 (tool result budget). Здесь — budget до вызова.
- Просмотры и удержание чужих YouTube-роликов не проверялись; выбор тем — редакционная оценка.
- Не запускать тяжёлые модели и облачные агенты.

## Решение для orsofey-scenarist

### Основная западная идея

**Название:** «Tool result budget: когда инструмент не вызывается, а действие откатывается».
**Крючок:** бюджет исчерпан — инструмент не вызывается, а не «попробуем».
**Петля:** budget → проверка до вызова → откат к дешёвому пути → честный блок.
**Файлы:** `scenariy-60-tool-result-budget.{json,docx}`, `scenariy-60-suflyor.txt`.

### Запасная идея

**Название:** «Агент сказал „done“. Это не receipt».
**Условие:** toy receipt ledger; проверять пустой, чужой и stale receipt до следующего действия.

### Основная новость

**Название:** «Усилил агента? Сначала докажи, что сможешь остановить».
**Крючок:** новый capability не проходит gate без telemetry и stop drill.
**Петля:** capability signal → monitor evidence → stop drill → human decision.
**Файлы:** `scenariy-61-capability-threshold-stop-drill.{json,docx}`, `scenariy-61-suflyor.txt`.

### Запасная новость

**Название:** «Auth error — не ответ. Consent denied, wrong user, callback — три разных статуса».
**Условие:** toy auth receipt matrix; не дублировать №40.

## Источники

1. [OpenAI — People must remain in control](https://openai.com/index/people-must-remain-in-control-of-the-future/) — 30.11.2026, evolving limits и monitorability.
2. [Google — Custom UI authentication layers](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/) — 20.11.2026, три auth-слоя и failure modes.
3. [Публичные разборы agent-фреймворков — budget vs «доступ включён»] — оценка, первоисточник не открыт; «только один источник, перепроверить».