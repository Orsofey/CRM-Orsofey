# Исследование: западные идеи и свежие новости — цикл 01.12.2026, 11:09 МСК

**Вопрос:** какие новые западные идеи и проверенные новости можно превратить в практические ролики Orsofey, не повторяя сценарии 02–39.
**Дата:** 01.12.2026, 11:09 МСК. Идеи — 30–90 дней; новости — 24.11–01.12.2026.
**Уверенность:** высокая по архитектуре и ограничениям первоисточников, средняя по выбору формата. OAuth, cloud agents, платные модели и production-запуски не выполнялись.

## Короткий ответ

1. **Основная западная идея:** custom agent UI требует трёх разных auth flows: user/workload identity, connector 3LO и on-demand tool OAuth. Демонстрация — toy auth matrix с cache miss, consent, retry и запретом общего root login на все инструменты.
2. **Запасная идея:** conversational commerce разделяет ingress, session state и agent swarm, а арифметику отдаёт deterministic tools. Проверять signature, resume cart, tokenized payment и повторную доставку без реальных списаний.
3. **Основная новость:** OpenAI предлагает evolving capability limits и обязательные safeguards перед преодолением thresholds. Демонстрация — toy capability gate: evidence monitoring, stop procedure и решение о расширении прав.
4. **Запасная новость:** Connected intelligence for in-house legal — reusable workflows с business context и human approval. Взять cited legal research card, не обещать экономию юридической работы.

## Что выяснили

### 1. Прямой угол: custom UI забирает auth-ответственность у встроенного приложения

**Факт:** 20.11.2026 Google описал три слоя для custom Gemini Enterprise UI: StreamAssist identity, Federated Connector 3LO и per-tool OAuth через GCP Auth Manager. [Google Developers](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/).

**Факт:** для human users применяются Google Identity или Workforce Identity Federation. Для non-personalized backend bots используется Workload Identity Federation: все requests видны как одна workload identity.

**Факт:** выбор зависит от нужных document ACLs, isolated history и restricted agent permissions. Service Account JSON keys не нужны для описанных keyless patterns.

**Оценка:** демонстрация начинается с выбора `personalized user` или `shared bot`, а не с кнопки «подключить всё». Неправильный identity pattern ломает per-user boundaries.

### 2. Авторы и люди: connector и tool OAuth работают в разное время

**Факт:** автор — Neeraj Agrawal. Federated Connectors используют per-user 3LO и managed Keystore. Customer BE не сохраняет third-party credentials в собственной базе.

**Факт:** connector flow включает discovery, Keystore check, consent popup, code exchange и включение data store ID в StreamAssist query.

**Факт:** custom ADK agent с root-level OAuth блокирует всего агента заранее, даже если пользователь хочет один общий вопрос без protected tools.

**Факт:** on-demand tool OAuth проверяет Token Vault только при protected tool call, затем после validation запрос повторяется с cache hit.

**Оценка:** UX лучше строить как `query → cache check → optional consent → retry`, а не как обязательный login перед любым prompt.

### 3. Жалобы и неудачи: auth popup не должен маскировать неверный boundary

**Факт:** root-level OAuth на agent registration связан со встроенным Gemini UI и создаёт upfront blocking для multi-tool assistants.

**Факт:** custom domain требует отдельного origin handoff для callback postMessage. Это отдельная точка отказа, а не универсальный redirect.

**Факт:** machine identity не заменяет individual user identity для per-user ACLs и connectors. Общий backend identity подходит для общей knowledge base, но не для private history.

**Оценка:** честный блок должен включать cache miss, consent denied, wrong user, retry failure и отсутствие токена в logs. Секреты и реальные OAuth tokens не нужны для проверки.

### 4. Деньги: token vault снижает повторную работу, а не цену ошибок

**Факт:** Keystore/Token Vault хранит refresh tokens управляемо, поэтому последующие queries проходят без новых popups.

**Факт:** User или Workforce Pool group также требует соответствующий IAM role и Gemini Enterprise license. Аутентификация сама по себе не отменяет IAM.

**Оценка:** стоимость включает implementation трёх flows, callback support, token lifecycle и ошибки доступа. Не считать только число model calls.

**Догадка:** on-demand auth сократит ненужные consent prompts, но усложнит retry и наблюдаемость. Это проверяется на toy logs, не обещается как готовый результат.

### 5. Новость: capability threshold требует доказательства до расширения

**Факт:** 30.11.2026 OpenAI предложил evolving limits относительно людей и обязательные safeguards перед преодолением capability thresholds. [OpenAI](https://openai.com/index/people-must-remain-in-control-of-the-future/).

**Факт:** первый порог предлагается связать с monitorability и использовать perplexity вместе с другими evaluations. Это предложение, а не готовый общий стандарт.

**Оценка:** практический сюжет — toy gate: capability signal, telemetry coverage, stop drill и human approval до включения более сильного действия.

### 6. Люди, жалобы и деньги: competitive cost safety work тоже существует

**Факт:** OpenAI упоминает паузу training и evaluation самых capable models для safety/security work с реальной competitive cost. Значит, ограничения имеют цену и не являются бесплатным PR.

**Факт:** сложность мониторинга растёт вместе с capabilities. Поэтому статическая политика «разрешено навсегда» не покрывает новые режимы.

**Оценка:** evidence checklist должен показать, что изменилось после нового capability: новый tool, больше autonomy, больше пользователей или новый источник данных.

**Догадка:** пороговые review перед расширением дешевле расследования после инцидента, но требуют записанных критериев и владельца решения.

### 7. Запасная идея: deterministic commerce вместо монолитного prompt

**Факт:** 27.10.2026 HappyDelivery разделил ingress, Redis session/cart и LangGraph swarm. [Google Developers](https://developers.googleblog.com/building-conversational-commerce-with-multi-agent-swarms-on-gcp-a-working-prototype/).

**Факт:** ingress проверяет signatures и нормализует messages, session хранит preferences/cart, а totals и charges выполняют deterministic Python tools. Платёжный token не попадает в prompt.

**Оценка:** запасной сюжет — toy order: signature rejection, cart resume, swap item, deterministic total и fake charge. Не подключать Stripe или WhatsApp.

### 8. Запасная новость: legal workflow начинается с контекста и источника

**Факт:** 23.11.2026 OpenAI опубликовал webinar про in-house legal: business context, reusable workflows и outside counsel. [Webinar](https://openai.com/business/learn/connected-intelligence-for-in-house-legal).

**Ограничение:** независимых метрик эффекта нет — **только один источник** и описание формата. Не переносить скорость или качество legal answers как факт.

**Оценка:** запасной сюжет — toy legal research card: cited clause, business constraint, draft и approval перед отправкой юристу.

## Ролики

| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| **Three auth layers for custom agent UI** | 20.11 | Toy auth matrix | Общий prompt работает, protected tool просит consent | Видна разница user/bot, connector и per-tool auth | **Основная, №40** |
| Conversational commerce | 27.10 | Toy order pipeline | Повторная доставка не создаёт второй charge | Deterministic math и session state | Запасная; только fake charge |
| **Capability safeguards** | 30.11 | Toy capability gate | Новый уровень действия не пропускается без monitoring | Усиление через evidence и stop drill | **Основная новость, №41** |
| Connected legal intelligence | 23.11 | Cited legal card | Draft нельзя отправить без business context | Reusable workflow и human approval | Запасная новость |
| Semantic governance/AAD | 16–23.11 | Уже №27 и №36 | Intent/anomaly checks заняты | Здесь именно auth identity flows | Не дублировать |
| Ironwood/agents runtime | 16–30.11 | Уже №25 и №39 | Runtime и масштаб заняты | Здесь identity и threshold evidence | — |

## Конкуренты / игроки

| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| Gemini custom UI auth | User/workload identity, connector 3LO, tool OAuth | Интеграция, IAM, token lifecycle | Per-user ACLs и on-demand consent | Несколько flows и callback failure modes |
| Root-level agent OAuth | Единая авторизация агента | Простая настройка | Подходит одному protected agent | Блокирует все tools заранее |
| HappyDelivery | Decoupled commerce swarm | LLM calls, Redis, infra | Deterministic math и persistent cart | Swarm latency и operational complexity |
| Capability safeguards | Evolving thresholds и monitorability | Safety work и paused rollout | Evidence перед расширением | Нет готового общего стандарта |
| Connected legal intelligence | Reusable legal workflows | Webinar; метрики не указаны | Business context и outside counsel | Нет независимых результатов |

## Что говорят люди

- **Neeraj Agrawal:** root-level OAuth блокирует весь agent upfront, поэтому protected tools получают OAuth on demand. [Источник](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/).
- **HappyDelivery:** арифметика отдана deterministic tools, а платёжный token не попадает в prompt. [Источник](https://developers.googleblog.com/building-conversational-commerce-with-multi-agent-swarms-on-gcp-a-working-prototype/).
- **OpenAI:** следующий capability threshold должен требовать доказанных safeguards и monitorability. [Источник](https://openai.com/index/people-must-remain-in-control-of-the-future/).
- **RU-контекст:** прямых свежих русскоязычных разборов custom UI auth и capability thresholds через доступные источники не найдено. Практический RU-угол — toy identity map и capability gate.

## Дыры и проверки перед записью

- Для №40 использовать dummy identities и fake Token Vault, без настоящих OAuth apps, credentials и callback domains.
- Проверить personalized/shared identity, cache miss, consent, denied, retry, wrong user и отсутствие токена в logs.
- Для №41 использовать toy capability evidence: новый tool, больше autonomy, monitoring gap и stop drill.
- Не выдавать предложение OpenAI за готовый отраслевой стандарт или доказательство безопасности.
- Для commerce использовать только fake cart и fake payment token, без Stripe и реальных списаний.
- Не запускать тяжёлые модели и облачные агенты.
- Просмотры и удержание чужих YouTube-роликов не проверялись; выбор тем — редакционная оценка.

## Решение для orsofey-scenarist

### Основная западная идея

**Название:** «Не один login на всё: три слоя доступа агента».
**Крючок:** обычный prompt проходит без popup, protected tool получает cache miss и запускает consent.
**Петля:** identity → connector/tool auth → retry → отсутствие токена в логах.
**Файлы:** `scenariy-40-custom-agent-three-auth-layers.{json,docx}`, `scenariy-40-suflyor.txt`.

### Запасная идея

**Название:** «Повторная доставка заказа не должна создать вторую оплату».
**Условие:** toy cart и fake charge; проверять HMAC, cart resume и idempotency.

### Основная новость

**Название:** «Усилил агента? Сначала докажи, что сможешь остановить».
**Крючок:** новый capability не проходит gate без telemetry и отработанного stop drill.
**Петля:** capability signal → monitor evidence → stop drill → human decision.
**Файлы:** `scenariy-41-capability-monitor-stop-drill.{json,docx}`, `scenariy-41-suflyor.txt`.

### Запасная новость

**Название:** «Legal-агенту нужен не prompt, а business context и approval».
**Условие:** toy cited workflow card; не отправлять draft внешнему юристу.

## Источники

1. [Google — Custom UI authentication layers](https://developers.googleblog.com/how-to-handle-user-connector-and-agent-auth-in-gemini-enterprise-with-a-custom-ui/) — 20.11.2026, identity, connectors и per-tool OAuth.
2. [Google — HappyDelivery multi-agent swarm](https://developers.googleblog.com/building-conversational-commerce-with-multi-agent-swarms-on-gcp-a-working-prototype/) — 27.10.2026, session state и deterministic tools.
3. [OpenAI — People must remain in control](https://openai.com/index/people-must-remain-in-control-of-the-future/) — 30.11.2026, evolving limits и monitorability.
4. [OpenAI — Connected intelligence for in-house legal](https://openai.com/business/learn/connected-intelligence-for-in-house-legal) — 23.11.2026, reusable workflows и business context.
