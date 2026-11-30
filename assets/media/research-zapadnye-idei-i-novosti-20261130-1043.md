# Исследование: западные идеи и свежие новости — цикл 30.11.2026, 10:43 МСК

**Вопрос:** какие новые западные идеи и проверенные новости можно превратить в практические ролики Orsofey, не повторяя сценарии 02–31.
**Дата:** 30.11.2026, 10:43 МСК. Идеи — 30–90 дней; новости — 23–30.11.2026.
**Уверенность:** высокая по архитектуре и ограничениям первоисточников, средняя по выбору формата. Git-записи, платные модели, NASA downloads и внешние submissions не выполнялись.

## Короткий ответ

1. **Основная западная идея:** Pando масштабирует agentic Git через independent ref updates, causal consistency и reusable packfiles. Демонстрация — toy simulator: разные refs не блокируют друг друга, один ref получает conflict, а multi-branch snapshot честно показывает разное время.
2. **Запасная идея:** GitHub Copilot Evals сохраняет repeatable behavior tests для skills, custom agents и MCP. Сравнивать saved runs после изменения, учитывая costs, execution effects и то, что passing check не гарантирует стабильность.
3. **Основная новость:** Astra/Codex помогли двум amateur astronomers отобрать potential exoplanets в public Kepler/TESS data. Демонстрация — synthetic light curve: candidate detector, альтернативные объяснения и независимый review без объявления открытия.
4. **Запасная новость:** Intentful использует dot Aria для исследования и proposals, но финальное решение и outgoing email остаются за человеком. Взять approval/permission checklist, не переносить customer-story timing на свои задачи.

## Что выяснили

### 1. Прямой угол: agentic scale состоит из writers и readers

**Факт:** 02.11.2026 OpenAI опубликовал Pando, Git-compatible backend для монорепозитория. Независимые branches обновляются параллельно, а packfiles переиспользуются между fetches. [OpenAI](https://openai.com/index/scaling-git-at-openai/).

**Факт:** updates одного ref сериализуются, но читатель нескольких branches не получает гарантированный единый момент времени по всему repository. Это causal consistency, не repository-wide point-in-time snapshot.

**Факт:** protocol `packfile-uri` действительно позволяет серверу отдать часть response как URIs; клиент скачивает и индексирует их до connectivity check. [Git Docs](https://git-scm.com/docs/packfile-uri).

**Оценка:** практическая демонстрация — toy refs и packs, не ещё один benchmark скорости. Показать conflict только на одном ref, reusable pack с dependency и осмысленный отказ отсутствующего объекта.

### 2. Авторы и люди: сохранить Git workflow, изменить компромиссы backend

**Факт:** авторы — Aaron Friel, Taylor Blau и Ted Nyman. Pando сохраняет Git protocol и client, поэтому инженеры и agents не обязаны менять привычный workflow одновременно с backend.

**Факт:** разработчики выбрали два компромисса: causal consistency вместо repository-wide consistency и reusable packs вместо индивидуальной pack generation для каждого клиента.

**Факт:** миграция началась с read/write-through proxy к прежней системе. Затем workloads и integrations переносились поэтапно, без остановки инженерной работы.

**Оценка:** Orsofey полезнее не Pando как продукт, а migration pattern: сначала compatibility и conformance, затем трафик, затем оптимизация. Не начинать с переписки source control из-за роста agents.

### 3. Жалобы и неудачи: параллельность переносит bottleneck в coordination

**Факт:** в материале описаны медленные fetches/pushes и failed merges до Pando. В modeled 3PC каждый push требует coordination rounds, а в WAL даже unrelated branches конкурируют за общий manifest.

**Факт:** reusable pack может содержать лишние для клиента objects. Ограничение advertised refs уменьшает coordination и помогает reuse, но repeated/stacked pushes могут пересылать больше данных.

**Факт:** interactive comparison на странице помечен как synthetic teaching models, не production benchmarks. Все опубликованные production latency, traffic, cache и timing numbers — **только один источник**, OpenAI; в сценарий они не переносятся.

**Оценка:** честный тест должен показать не только пропускную способность, но и dependency failure, разные branch versions и цену duplicate bytes. Иначе causal consistency будет выглядеть бесплатной.

### 4. Деньги: cache экономит CPU, но не отменяет bandwidth и metadata

**Факт:** Pando хранит incoming pack как immutable blob и записывает ref version с dependencies. Fetch выбирает сохранённые packs вместо повторного unpack/pack на каждом server.

**Факт:** background compaction уменьшает число packfiles и ускоряет planning. Пакеты разных уровней сохраняются и используются для разных have/want.

**Оценка:** полная стоимость — blob storage, metadata reads, cache, duplicate client bytes и сложность recovery. Нельзя называть reusable packs бесплатными только из-за меньшего CPU.

**Догадка:** на маленьком репозитории сначала стоит измерить coordination и повторную pack generation, а не строить отдельный backend. Это редакционная рекомендация, не вывод из production-цифр OpenAI.

### 5. Новость: два amateur workflows дошли до candidates, не до подтверждённых планет

**Факт:** 24.11.2026 OpenAI рассказал о Kevin Bond и Ethan Byrd. Один agent scan отбирает сигналы, другой выполняет более подробные checks; затем независимые astronomers получают candidates. [OpenAI](https://openai.com/index/searching-for-distant-planets-with-astra/).

**Факт:** SETI Institute astronomer независимо нашёл два одинаковых сигнала в Kepler data. Причина сигналов пока не установлена; дополнительные observations могут занять много времени.

**Факт:** Byrd передал один сильный candidate исследователям TESS для дальнейшего анализа. Это не peer-reviewed confirmation и не доказательство планеты.

**Ограничение:** количество stars, candidates, периоды и размеры в материале — **только один источник**, OpenAI, кроме независимого факта public archives. В сценарии эти числа не используются.

**Оценка:** главный сюжет — переход от красивого periodic dip к alternative explanations и independent review, а не «ИИ открыл планету».

### 6. Люди, жалобы и деньги: public data бесплатны, confirmation требует работы

**Факт:** transit — это повторяющееся уменьшение brightness, но binary stars и изменения температуры инструмента могут дать похожий сигнал. Нужны statistics, новые observations и иногда другой метод, например radial velocity.

**Факт:** NASA Exoplanet Watch позволяет запросить data, изучить light curve и использовать EXOTIC для анализа; результаты можно передать исследователям. [NASA](https://science.nasa.gov/citizen-science/exoplanet-watch/how-to-contribute/).

**Факт:** NASA Exoplanet Archive публично предоставляет Planetary Systems, candidates и false-positive related datasets. [Archive](https://exoplanetarchive.ipac.caltech.edu/).

**Оценка:** демонстрация на synthetic series должна содержать transit-like dip, binary-like dip и instrument step. Detector отбирает, reviewer понижает confidence до проверки, а автор не объявляет discovery.

**Догадка:** двухпроходный candidate funnel сократит ручной просмотр, но может отбросить редкий сигнал. Поэтому rejected cases и критерии нужно сохранять для повторной проверки.

### 7. Запасная идея: Copilot Evals сохраняет поведение, а не только ответ

**Факт:** 17.11.2026 GitHub выпустил Copilot Evals в public preview. Eval описывает realistic task, хороший результат и путь агента; saved runs сравниваются после изменения customization. [Changelog](https://github.blog/changelog/2026-11-17-github-copilot-evals-is-now-in-public-preview).

**Факт:** repository содержит skills create/review/improve/run/compare/setup, `/eval`, Canvas и MCP server. [GitHub Evals](https://github.com/github/evals).

**Факт:** run требует approval с disclosed execution effects и token/credit costs. Passing check не гарантирует правильность каждого следующего run. Saved results остаются локально в `.copilot/evals/results`; перед sharing их нужно review.

**Оценка:** запасной сюжет — маленький behavior fixture с входом, ожидаемыми evidence, запретом file changes и сравнением двух saved runs. Не запускать платные evals в этом цикле.

### 8. Запасная новость: proactive dot всё равно работает через permissions

**Факт:** 24.11.2026 Intentful описал Aria: анализ sitemaps и CRM, pricing model, proposal draft, сообщения и tasks. Marina выбирает доступные данные, комментирует draft и всегда проверяет outgoing email. [Customer story](https://openai.com/business/customer-stories/intentful-dots).

**Факт:** Aria заметила несовпадение renewal date и не перенесла его в новый draft. В другом случае обновила speaker notes после изменения slides и уведомила пользователя.

**Ограничение:** сроки, количество websites и эффект экономии времени принадлежат одному customer story — **только один источник**. Не переносить их на Orsofey CRM.

**Оценка:** запасной сюжет — toy approval matrix: read CRM, suggest price, edit draft, send email. Только первые три показывать отдельно от внешнего действия.

## Ролики

| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| **Pando: independent refs и reusable packs** | 02.11 | Toy Git simulator | Один ref получил conflict, остальные продолжились | Показывает coordination и consistency trade-off | **Основная, №32** |
| Copilot Evals | 17.11 | Saved-run comparison | Изменение skill сломало прежний behavior | Повторяемая проверка вместо одного ответа | Запасная; без платных runs |
| **Astra: candidates, not discovery** | 24.11 | Synthetic light curves | Периодический dip оказался не только planet-like | Естественная интрига и честная наука | **Основная новость, №33** |
| Intentful dot Aria | 24.11 | Approval matrix | Agent заметил неверную дату и остановил перенос | Практический proactive workflow с human control | Запасная новость |
| Agent runtime/evidence | 18–24.11 | Уже №16, №25, №28 | Общие acceptance и runtime заняты | Здесь только Git consistency и science validation | Не дублировать |
| Harness comparison | 17.11 | Уже запасная 00:08 | Повторять leaderboard нет смысла | Copilot Evals отделяется saved local runs | — |

## Конкуренты / игроки

| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| Pando / OpenAI | Git-compatible scalable backend | Внутренняя система; публичной цены нет | Ref parallelism, reusable packs, compatibility | Causal snapshot trade-off, duplicate bytes, metrics одного источника |
| Git packfile-uri | Передача packs через URIs | Часть Git protocol v2 | CDN/cache-friendly delivery | Нужны client support, dependency и connectivity checks |
| Copilot Evals | Saved behavior tests | Runs могут тратить tokens/credits | Result и trajectory, local saved comparisons | Execution effects, costs, passing не гарантия |
| Astra / Codex | Candidate research workflows | Зависит от модели и compute | Public data, multi-pass filters | Candidate не равен discovery, нужны experts |
| NASA Exoplanet Watch | Public data и analysis path | Бесплатные инструменты и data | Independent observations и submission | Confirmation требует времени и методики |
| Intentful dot | Research, proposals и proactive updates | Один customer story | Human-approved outgoing work и source context | Нет независимого подтверждения эффекта |

## Что говорят люди

- **OpenAI:** при agentic scale unrelated branches не должны ждать общую coordination point, но repository-wide snapshot перестаёт быть гарантией. [Источник](https://openai.com/index/scaling-git-at-openai/).
- **Git Docs:** packfile-uri позволяет скачивать дополнительные packs перед connectivity check. [Источник](https://git-scm.com/docs/packfile-uri).
- **SETI Institute, Vishal Gajjar:** initial checks обнадёживают, но нужны follow-up observations. [Источник](https://openai.com/index/searching-for-distant-planets-with-astra/).
- **Marina Petrova:** выбирает доступные данные и проверяет outgoing email; финальное решение остаётся за человеком. [Источник](https://openai.com/business/customer-stories/intentful-dots).
- **RU-контекст:** прямых свежих русскоязычных разборов Pando и Astra через доступные источники не найдено. Практический RU-угол — toy simulator и собственный candidate review без выдуманных ссылок.

## Дыры и проверки перед записью

- Для №32 использовать toy refs/packs, не настоящий репозиторий и не production pushes.
- Проверить independent refs, same-ref conflict, different multi-branch versions, reusable pack dependency и duplicate bytes.
- Не приводить production numbers OpenAI: независимого подтверждения нет.
- Для №33 использовать synthetic light curves с заранее известной разметкой: transit-like, binary-like и instrument step.
- Не скачивать большие архивы, не вызывать платные модели и не отправлять candidates внешним исследователям.
- Не называть candidate открытием; сохранять rejected signals и alternative explanations.
- Проверить, что detector и reviewer не получают один и тот же заранее готовый вывод без evidence.
- Обе демонстрации лёгкие для 16 ГБ RAM и Iris Xe; тяжёлые модели не нужны.
- Просмотры и удержание чужих YouTube-роликов не проверялись; выбор тем — редакционная оценка.

## Решение для orsofey-scenarist

### Основная западная идея

**Название:** «Когда агенты пушат одновременно: почему Git упирается не в код».
**Крючок:** один ref получает conflict, остальные продолжают работу, а reusable pack проверяется на dependency.
**Петля:** parallel writes → causal reads → pack reuse → честный список trade-offs.
**Файлы:** `scenariy-32-agent-scale-git-consistency.{json,docx}`, `scenariy-32-suflyor.txt`.

### Запасная идея

**Название:** «Skill отвечает красиво. Copilot Evals проверяет, что он делает».
**Условие:** saved-run comparison и review execution effects/costs; не запускать платные evals.

### Основная новость

**Название:** «ИИ нашёл возможную планету. Почему это ещё не открытие».
**Крючок:** detector отмечает periodic dip, а reviewer показывает alternative explanation.
**Петля:** public data → candidate → false-positive checks → независимый review; финал различает lead и discovery.
**Файлы:** `scenariy-33-astra-candidate-not-discovery.{json,docx}`, `scenariy-33-suflyor.txt`.

### Запасная новость

**Название:** «Агент заметил неверную дату в proposal. Что всё равно проверяет человек».
**Условие:** toy approval matrix, не переносить customer-story сроки и не отправлять email.

## Источники

1. [OpenAI — Scaling Git at OpenAI](https://openai.com/index/scaling-git-at-openai/) — 02.11.2026, Pando architecture и trade-offs; metrics только один источник.
2. [Git — packfile-uri](https://git-scm.com/docs/packfile-uri) — protocol design и client requirements.
3. [GitHub — Copilot Evals preview](https://github.blog/changelog/2026-11-17-github-copilot-evals-is-now-in-public-preview) — 17.11.2026, saved behavior tests.
4. [GitHub Evals — repository](https://github.com/github/evals) — runs, costs, privacy и installation requirements.
5. [OpenAI — Searching for distant planets with Astra](https://openai.com/index/searching-for-distant-planets-with-astra/) — 24.11.2026, candidate workflow и limitations; масштабные цифры только один источник.
6. [NASA — Exoplanet Watch](https://science.nasa.gov/citizen-science/exoplanet-watch/how-to-contribute/) — public data, analysis и independent participation.
7. [NASA Exoplanet Archive](https://exoplanetarchive.ipac.caltech.edu/) — первичный public data catalog.
8. [OpenAI — Intentful dots](https://openai.com/business/customer-stories/intentful-dots) — 24.11.2026, proactive workflow и human approvals; customer story только один источник.
