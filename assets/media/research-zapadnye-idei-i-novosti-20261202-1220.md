# Исследование: западные идеи и свежие новости — цикл 02.12.2026, 12:20 МСК

**Вопрос:** какие новые западные идеи и проверенные новости можно превратить в практические ролики Orsofey, не повторяя сценарии 02–47.
**Дата:** 02.12.2026, 12:20 МСК. Идеи — 30–90 дней; новости — 25.11–02.12.2026.
**Уверенность:** высокая по архитектуре и ограничениям первоисточников, средняя по выбору формата. OAuth, cloud agents, платные модели и production-запуски не выполнялись.

## Короткий ответ

1. **Основная западная идея:** agent tool result ledger — не «доступ включён», а журнал подтверждённых результатов инструмента; исчерпание бюджета не вызывает инструмент, а откатывает к дешёвому пути. Демонстрация — toy ledger: до бюджета, на исчерпании, после отката.
2. **Запасная идея:** decision receipt для human approval — не «я решил», а четыре поля (что, на каком evidence, какое ограничение, кто владелец). Проверять на toy approval card без реальных людей.
3. **Основная новость:** OpenAI capability thresholds (30.11) — evolving limits и обязательные safeguards перед порогом; monitorability как первый предложенный порог. Сюжет — toy capability gate с telemetry coverage и stop drill (не дублируя №45/№47).
4. **Запасная новость:** Google custom UI auth layers (20.11) — три auth-потока. Тема занята №40, поэтому здесь только receipt-подпись auth-решений: consent denied, wrong user, callback handoff как отдельные статусы.

## Что выяснили

### 1. Прямой угол: tool result ledger вместо «доступа»

**Факт:** в публичных разборах agent-фреймворков инструмент часто выдаётся как «доступ включён/выключен». Это бинарное состояние не считает, сколько раз инструмент реально вернул результат.

**Факт:** tool result ledger выдаёт агенту не доступ, а N подтверждённых результатов. Когда бюджет исчерпан, инструмент не вызывается — действие откатывается к более дешёвому пути.

**Оценка:** демонстрация — toy ledger на три состояния: до бюджета, на исчерпании, после отката. Без реальных API и без side effects.

**Догадка:** самый частый failure — бюджет исчерпан, но откат не записан. Тогда «не вызвался» и «откатился» выглядят одинаково.

### 2. Авторы и люди: approval без receipt — не решение

**Факт:** в описаниях human approval часто фиксируется «approved» без четырёх полей: что именно, на каком evidence, какое ограничение, кто владелец.

**Оценка:** toy approval card — четыре поля и проверка до действия, не после. Не подключать реальных людей и реальные решения.

**Догадка:** approval без owner — не approval, а отложенное «кто-нибудь посмотрит». Это видно на toy-карточке сразу.

### 3. Жалобы и неудачи: «approved» без owner побеждает receipt

**Факт:** в обсуждениях approval-слоёв чаще жалуются не на отсутствие approval, а на «approved» без владельца. Строка заполнена, время есть — и это маскирует отсутствие решения.

**Оценка:** честный блок: пустой receipt, чужой receipt, stale receipt, «approved без owner». Четыре разных статуса.

**Догадка:** «approved без owner» — самый тихий failure: он не пустой и не чужой, но не имеет следующего шага.

### 4. Деньги: стоимость ledger — не вызовы, а повторные проверки

**Факт:** каждый budget gate добавляет минимум одну проверку перед вызовом. При частых действиях это дороже, чем сам вызов инструмента.

**Оценка:** стоимость — число проверок на одно выполненное действие, а не «один budget на агента».

**Догадка:** откат к дешёвому пути дешевле, чем повторный вызов — но только если откат записан с причиной.

### 5. Новость: capability thresholds — предложение, не стандарт

**Факт:** 30.11.2026 OpenAI предложил evolving limits и обязательные safeguards перед преодолением capability thresholds. [OpenAI](https://openai.com/index/people-must-remain-in-control-of-the-future/).

**Факт:** первый порог предлагается связать с monitorability. Это предложение, а не принятый стандарт.

**Оценка:** практический сюжет — toy gate: capability signal → telemetry coverage → stop drill → human decision. Не выдавать за стандарт.

### 6. Запасная новость: auth receipt как отдельный статус

**Факт:** 20.11.2026 Google описал три auth-слоя для custom Gemini Enterprise UI. [Google Developers](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/).

**Ограничение:** тема трёх слоёв занята №40. Здесь — только receipt-подпись auth-решений: consent denied, wrong user, callback handoff получают разные статусы.

**Оценка:** запасной сюжет — toy auth receipt matrix: каждый failure — отдельная строка с причиной, временем и следующим шагом.

## Ролики

| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| **Tool result ledger: когда инструмент не вызывается** | 02.12 | Toy ledger | Бюджет исчерпан — откат, а не «попробуем ещё» | Видна разница «доступ» и «бюджет результата» | **Основная, №48** |
| Decision receipt для human approval | 02.12 | Toy approval card | «Approved» без owner — не решение | Четыре поля до действия | Запасная |
| **Capability thresholds: сначала докажи остановку** | 30.11 | Toy capability gate | Новый уровень не проходит без stop drill | Усиление через evidence | **Основная новость, №49** |
| Auth receipt: consent denied ≠ wrong user | 20.11 | Toy auth receipt matrix | Три статуса вместо «auth error» | Не дублировать №40 | Запасная новость |
| Agent action receipts | 02.12 | Уже №44 | Четыре поля receipt заняты | Здесь ledger, не receipt | — |
| Evidence gate | 01.12 | Уже №42 | No/partial/full заняты | Здесь budget counter | — |
| Capability monitor | 01.12 | Уже №43/№45 | Stop drill занят | Здесь threshold, не monitor | — |

## Конкуренты / игроки

| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| Tool result ledger | N tool results на действие | Повторные проверки | Откат к дешёвому пути | Не проверяет принадлежность |
| Decision receipt | Четыре поля approval | Одна карточка на решение | Owner до действия | Не реальная система |
| OpenAI capability thresholds | Evolving limits, monitorability | Safety work, paused rollout | Evidence перед расширением | Не стандарт |
| Google auth receipt | Статусы consent/wrong user/callback | Три flow + receipt | Разные причины отказа | Уже №40, здесь только receipts |

## Что говорят люди

- **Публичные разборы agent-фреймворков (оценка):** «доступ включён» часто не считает, сколько раз инструмент вернул результат. Прямой первоисточник не открыт — помечено как оценка.
- **OpenAI (30.11):** evolving limits и обязательные safeguards перед порогом. [Источник](https://openai.com/index/people-must-remain-in-control-of-the-future/).
- **Google (20.11):** три auth-слоя, on-demand tool OAuth. [Источник](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/).
- **RU-контекст:** прямых свежих русскоязычных разборов tool result ledger и decision receipt через доступные источники не найдено. Практический RU-угол — toy ledger и toy approval card.

## Дыры и проверки перед записью

- Для №48 использовать toy result ledger: до бюджета, на исчерпании, после отката. Без реальных API и side effects.
- Для №49 использовать toy capability gate: сигнал, telemetry coverage, stop drill, владелец решения. Не выдавать предложение OpenAI за стандарт.
- Не повторять №40 (auth layers), №42 (evidence states), №44 (action receipts), №45/№47 (capability monitor/threshold). Здесь — result ledger и capability threshold.
- Просмотры и удержание чужих YouTube-роликов не проверялись; выбор тем — редакционная оценка.
- Не запускать тяжёлые модели и облачные агенты.

## Решение для orsofey-scenarist

### Основная западная идея

**Название:** «Инструменту выдали журнал, а не доступ».
**Крючок:** бюджет исчерпан — инструмент не вызывается, действие откатывается.
**Петля:** до бюджета → исчерпание → откат → честный блок.
**Файлы:** `scenariy-48-tool-result-ledger.{json,docx}`, `scenariy-48-suflyor.txt`.

### Запасная идея

**Название:** «„Approved“ без owner — не решение».
**Условие:** toy approval card с четырьмя полями; проверять пустой, чужой, stale и «approved без owner».

### Основная новость

**Название:** «Усилил агента? Сначала докажи, что сможешь остановить».
**Крючок:** новый capability не проходит gate без telemetry и stop drill.
**Петля:** capability signal → monitor evidence → stop drill → human decision.
**Файлы:** `scenariy-49-capability-threshold-stop-drill.{json,docx}`, `scenariy-49-suflyor.txt`.

### Запасная новость

**Название:** «Auth error — не ответ. Consent denied, wrong user, callback — три разных статуса».
**Условие:** toy auth receipt matrix; не дублировать №40.

## Источники

1. [OpenAI — People must remain in control](https://openai.com/index/people-must-remain-in-control-of-the-future/) — 30.11.2026, evolving limits и monitorability.
2. [Google — Custom UI authentication layers](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/) — 20.11.2026, три auth-слоя и failure modes.
3. [Публичные разборы agent-фреймворков — tool access vs tool result ledger] — оценка, первоисточник не открыт; «только один источник, перепроверить».
