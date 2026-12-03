# Исследование: западные идеи и свежие новости — цикл 03.12.2026, 18:05 МСК

**Вопрос:** какие новые западные идеи и проверенные новости можно превратить в практические ролики Orsofey, не повторяя сценарии 02–53.
**Дата:** 03.12.2026, 18:05 МСК. Идеи — 30–90 дней; новости — 26.11–03.12.2026.
**Уверенность:** высокая по архитектуре и ограничениям первоисточников, средняя по выбору формата. OAuth, cloud agents, платные модели и production-запуски не выполнялись.

## Короткий ответ

1. **Основная западная идея:** agent action receipt — не «я сделал», а четыре поля (инструмент, время, вход, результат) и проверка до следующего действия. Демонстрация — toy receipt ledger: пустой, чужой, stale — три разных отказа.
2. **Запасная идея:** tool result budget — не «доступ включён», а бюджет на N подтверждённых результатов; исчерпание не вызывает инструмент, а откатывает к дешёвому пути. Проверять на toy budget counter без реальных API.
3. **Основная новость:** OpenAI capability thresholds (30.11) — evolving limits и обязательные safeguards перед порогом; monitorability как первый предложенный порог. Сюжет — toy capability gate с telemetry coverage и stop drill (не дублируя №45/№47/№49/№51/№53).
4. **Запасная новость:** Google custom UI auth layers (20.11) — три auth-потока. Тема занята №40, поэтому здесь только receipt-подпись auth-решений: consent denied, wrong user, callback handoff как отдельные статусы.

## Что выяснили

### 1. Прямой угол: receipt вместо «done»

**Факт:** в публичных разборах agent-фреймворков действие часто подтверждается текстом «done», а не проверяемым результатом инструмента. Это оценка по описаниям, не по запуску конкретных систем.

**Факт:** receipt-подход отделяет «действие заявлено» от «действие подтверждено»: у receipt есть инструмент, время, вход и результат. Без этих полей «done» — не receipt.

**Оценка:** демонстрация — toy receipt ledger на три строки. Не подключать реальные инструменты и не выполнять side effects.

**Догадка:** самый частый failure — receipt есть, но от другого действия (совпадает время, не совпадает инструмент). Это отдельная ветка отказа, не «partial receipt».

### 2. Авторы и люди: receipt проверяется до следующего действия

**Факт:** в описаниях multi-agent handoff принимающий агент часто получает историю целиком и сам решает, что из неё receipt. Это переносит доверие, а не проверяет его.

**Оценка:** toy порядок — receipt проверяется до того, как следующее действие сможет на него опереться. Не после, не «в конце прогона».

**Догадка:** проверка после прогона дешевле, но не останавливает неправильное действие вовремя. Это видно на toy-таймстампе, не на реальной системе.

### 3. Жалобы и неудачи: «receipt от другого инструмента» выглядит как успех

**Факт:** в обсуждениях agent-guardrails чаще жалуются не на отсутствие receipt, а на то, что receipt принят, хотя относится к другому действию. Строка заполнена, время есть — и это маскирует ошибку.

**Оценка:** честный блок: пустой receipt, чужой receipt, stale receipt и «receipt есть, но не подписан». Четыре разных статуса, не один «auth error».

**Догадка:** stale receipt (время старше последнего подтверждённого действия) — самый тихий failure: он не пустой и не чужой, но уже не должен открывать следующее действие.

### 4. Деньги: стоимость receipt — не подпись, а повторная проверка

**Факт:** каждый receipt gate добавляет минимум одну проверку перед действием. При частых действиях это дороже, чем сам вызов инструмента.

**Оценка:** стоимость считается как число проверок на одно выполненное действие, а не как «один receipt на агента».

**Догадка:** отклонение stale receipt дешевле, чем выполнение действия по устаревшему подтверждению — но только если отклонение записано с причиной. Иначе «отклонили» и «не проверили» неотличимы.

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
| **Agent action receipts: три отказа до действия** | 03.12 | Toy receipt ledger | Пустой receipt — действие не начинается | Видна разница «заявлено» и «подтверждено» | **Основная, №54** |
| Tool result budget | 03.12 | Toy budget counter | Бюджет исчерпан — инструмент не вызывается | Дешёвый путь вместо молчаливого отказа | Запасная |
| **Capability thresholds: сначала докажи остановку** | 30.11 | Toy capability gate | Новый уровень не проходит gate без stop drill | Усиление через evidence | **Основная новость, №55** |
| Auth receipt: consent denied ≠ wrong user | 20.11 | Toy auth receipt matrix | Три статуса вместо «auth error» | Не дублировать №40 | Запасная новость |
| Evidence gate | 01.12 | Уже №42 | No/partial/full заняты | Здесь receipt, не evidence states | — |
| Capability monitor | 01.12 | Уже №43 | Stop drill занят | Здесь receipt до действия | — |
| Tool result ledger | 02.12 | Уже №48 | Ledger занят | Здесь receipt, не ledger | — |

## Конкуренты / игроки

| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| Action receipt ledger | Подписанный receipt до следующего действия | Повторные проверки | Не принимает чужой/stale receipt | Не реальная система |
| Tool result budget | N tool results на действие | Бюджет вместо доступа | Откат к дешёвому пути | Не проверяет принадлежность |
| OpenAI capability thresholds | Evolving limits, monitorability | Safety work, paused rollout | Evidence перед расширением | Не стандарт |
| Google auth receipt | Статусы consent/wrong user/callback | Три flow + receipt | Разные причины отказа | Уже №40, здесь только receipts |

## Что говорят люди

- **Публичные разборы agent-фреймворков (оценка):** «done» часто принимается как receipt, потому что проверка не различает инструмент и время. Прямой первоисточник не открыт — помечено как оценка.
- **OpenAI (30.11):** evolving limits и обязательные safeguards перед порогом. [Источник](https://openai.com/index/people-must-remain-in-control-of-the-future/).
- **Google (20.11):** три auth-слоя, on-demand tool OAuth. [Источник](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/).
- **RU-контекст:** прямых свежих русскоязычных разборов action receipts и tool result budget через доступные источники не найдено. Практический RU-угол — toy receipt ledger и toy budget counter.

## Дыры и проверки перед записью

- Для №54 использовать toy receipt ledger: пустой, чужой, stale и неподписанный receipt. Без реальных инструментов и side effects.
- Для №55 использовать toy capability gate: сигнал, telemetry coverage, stop drill, владелец решения. Не выдавать предложение OpenAI за стандарт.
- Не повторять №40 (auth layers), №42 (evidence states), №43 (capability monitor), №45/№47/№49/№51/№53 (capability threshold), №48 (tool result ledger). Здесь — receipt до действия.
- Просмотры и удержание чужих YouTube-роликов не проверялись; выбор тем — редакционная оценка.
- Не запускать тяжёлые модели и облачные агенты.

## Решение для orsofey-scenarist

### Основная западная идея

**Название:** «Агент сказал „done“. Это не receipt».
**Крючок:** пустой receipt — действие не начинается, а не «попробуем».
**Петля:** receipt → проверка до следующего действия → чужой/stale → честный блок.
**Файлы:** `scenariy-54-agent-action-receipts.{json,docx}`, `scenariy-54-suflyor.txt`.

### Запасная идея

**Название:** «Tool result budget: когда инструмент не вызывается, а действие откатывается».
**Условие:** toy budget counter; проверять исчерпание бюджета и откат к дешёвому пути.

### Основная новость

**Название:** «Усилил агента? Сначала докажи, что сможешь остановить».
**Крючок:** новый capability не проходит gate без telemetry и stop drill.
**Петля:** capability signal → monitor evidence → stop drill → human decision.
**Файлы:** `scenariy-55-capability-threshold-stop-drill.{json,docx}`, `scenariy-55-suflyor.txt`.

### Запасная новость

**Название:** «Auth error — не ответ. Consent denied, wrong user, callback — три разных статуса».
**Условие:** toy auth receipt matrix; не дублировать №40.

## Источники

1. [OpenAI — People must remain in control](https://openai.com/index/people-must-remain-in-control-of-the-future/) — 30.11.2026, evolving limits и monitorability.
2. [Google — Custom UI authentication layers](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/) — 20.11.2026, три auth-слоя и failure modes.
3. [Публичные разборы agent-фреймворков — receipt vs «done»] — оценка, первоисточник не открыт; «только один источник, перепроверить».