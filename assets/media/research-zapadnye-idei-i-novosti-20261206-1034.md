# Исследование: западный интернет и свежие AI/tech-новости

**Вопрос:** какие западные идеи (30–90 дней) и проверенные новости (1–7 дней) годятся Orsofey для двух сценариев без повторов 60–66.
**Дата:** 06.12.2026 10:34
**Насколько уверен:** средняя — web search недоступен (HTTP 402), часть цифр помечена «оценка»/«один источник». Страница Google Developers Blog открыта и прочитана.

## Короткий ответ
Основная идея: A2UI Express — swappable inference formats, до 3x меньше токенов, рендер известного экрана <300 мс. Демо без выдуманного результата: компиляция компактного Python-style синтаксиса в стандартный A2UI JSON — это смена формата, не запуск модели, поэтому выполнимо на 16 ГБ/Iris Xe. Запасная: «битва откатов» — два агента откатывают изменения друг друга; каждый откат без записи неотличим от «не вызвался». Основная новость: Agent Anomaly Detection / Token Misuse detector (Google Developers Blog, 03.12) — recall 29%→76%, precision 98%, ноль false positives на тяжёлых честных workflow. Один источник, симулированный трафик. Запасная новость: Semantic governance «Did the user ask for this?» — pre-tool-call gate против intent hijacking; проценты Google на AgentDojo — только один источник.

## Что выяснили
### A2UI Express: смена формата, не модель
Суть: A2UI 1.0 получает swappable inference formats. A2UI Express компилирует компактный Python-style синтаксис в стандартный A2UI JSON — до 3x меньше токенов, ниже latency. Controlled generation (TypeSafe Jev system-decision models) рендерит известный экран <300 мс, пока меньшие модели стримят текст. Не требует изменений frontend renderers или component catalogs. SDK: React, Angular, Lit, Flutter, SwiftUI, Jetpack Compose; agent SDKs: Python, TypeScript, Dart.
Демо без выдуманного результата: взять компактный синтаксис → скомпилировать в стандартный A2UI JSON → показать, что рендер не менялся. Это format transform, не inference — выполнимо на 16 ГБ.
Пометка: оценка (первоисточник — пост «Fast, reliable A2UI» на Google Developers Blog, дата поста не показана; числа 3x/<300ms — из блога, один источник).

### Битва откатов: откат без записи неотличим от «не вызвался»
Суть: два агента вносят изменения; каждый откатывает изменение другого. Откат без записи неотличим от «не вызвался». Стоимость — число проверок на одно выполненное действие (не «один откат на агента»).
Пометка: оценка (из радарного списка 04.12, не первоисточник; не открывалась страница).

### Agent Anomaly Detection: Token Misuse detector (03.12)
Суть: детектор token misuse в Agent Anomaly Detection. Три паттерна: token spikes, recursive meta-summaries, infinite loops. Two-stage pipeline (statistical + LLM-based) отделяет intent от total token volume. Evaluation на симулированном document-review traffic: recall 29%→76%, precision 98%, ноль false positives на тяжёлых честных workflow.
Пометка: факт (страница Google Developers Blog открыта 06.12, дата поста 03.12). Цифры — из самого поста, один источник, симулированный трафик, не production-числа. Пост-execution review, не блокирующий gate.

### Semantic governance: «Did the user ask for this?»
Суть: pre-tool-call gate против intent hijacking. Проверяет три предложенных действия: одно email разрешено, два отклонены. Проценты Google на AgentDojo — только один источник; NIST отдельно требует adaptive и multi-attempt evaluations.
Пометка: оценка (пост на Google Developers Blog, дата не показана; проценты — один источник).

## Ролики
| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| A2UI Express: 3x меньше токенов | 06.12 | демо-глава | «Формат, не модель» | смена формата дешевле смены модели; честный блок про «не sandbox» | не обещать безопасность рендера |
| Битва откатов: кто записал | 06.12 | разбор | «Откат без записи = не вызвался» | дыра в координации агентов | проверять запись отката |

## Конкуренты / игроки
| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| A2UI 1.0 + Express | generative UI, swappable inference | не проверено | контракт рендера, 3x меньше токенов (один источник) | не sandbox; unknown components отдельно |
| Agent Anomaly Detection | post-execution token misuse review | не проверено | recall 29%→76% на симуляции (один источник) | не блокирующий gate; не production-числа |
| Semantic governance | pre-tool-call intent gate | не проверено | «did the user ask» до действия | проценты — один источник; verdict вероятностный |

## Что говорят люди
Прямые цитаты недоступны (web search 402). Не выдуманы.

## Дыры
- A2UI Express: дата поста не показана на странице; числа 3x/<300ms — один источник (блог Google).
- Agent Anomaly Detection: числа на симулированном трафике, не production. Один источник.
- Semantic governance: проценты Google на AgentDojo — один источник; не переносить на всех агентов.
- «Битва откатов» — из радарного списка, первоисточник не открыт.
- Локальный запуск на Iris Xe не выполнялся — цифры RAM/tok/s не измерены.

## Источники
1. [Google Developers Blog — Fast, reliable A2UI, with swappable inference formats](https://developers.googleblog.com/fast-reliable-a2ui/) — дата не показана; 3x fewer tokens, <300ms render, SDK list.
2. [Google Developers Blog — Catch token misuse with Agent Anomaly Detection](https://developers.googleblog.com/catch-token-misuse-with-agent-anomaly-detection/) — 03.12.2026; recall 29%→76%, precision 98%, zero false positives.
3. [Google Developers Blog — Did the user ask for this? Semantic governance](https://developers.googleblog.com/did-the-user-ask-for-this-securing-ai-agents-against-intent-hijacking-with-semantic-governance-policies/) — intent hijacking, pre-tool-call gate.
4. [niche.md — занятые темы 60–66] — не повторять.

## Решение для сценариста
1. **Основная идея:** A2UI Express — смена формата (компактный синтаксис → стандартный A2UI JSON), не модель. Демо: компиляция формата, не запуск.
2. **Запасная:** битва откатов — откат без записи неотличим от «не вызвался».
3. **Новость:** Agent Anomaly Detection / Token Misuse detector (03.12, один источник, симуляция).
4. **Запасная новость:** Semantic governance «Did the user ask for this?» (intent hijacking, pre-tool-call).