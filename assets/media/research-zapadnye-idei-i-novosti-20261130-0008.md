# Исследование: западные идеи и свежие новости — цикл 30.11.2026, 00:08 МСК

**Вопрос:** какие новые западные идеи и проверенные новости можно превратить в практические ролики Orsofey, не повторяя сценарии 02–27.
**Дата:** 30.11.2026, 00:08 МСК. Идеи — 30–90 дней; новости — 23–30.11.2026.
**Уверенность:** высокая по опубликованным workflow и техническим ограничениям, средняя по выбору формата. Платные модели, внешние CI и production-запуски не выполнялись.

## Короткий ответ

1. **Основная западная идея:** Performance Factory — regression task заканчивается не diagnosis или pull request, а проверкой восстановления baseline; отдельный adversarial reviewer пытается опровергнуть причину и fix. Демонстрация — toy incident с контрольной группой и повторным открытием неверного diagnosis.
2. **Запасная идея:** сравнение agent harnesses только на совпадающих модели и reasoning effort, с resolution, cost и run-to-run variation одновременно. Не смешивать разные модели и не выбирать победителя по одному запуску.
3. **Основная новость:** `upload-code-coverage` теперь падает на не-Cobertura report вместо видимости успешной загрузки без coverage. Демонстрация — локальный preflight для LCOV, Cobertura XML и частично повреждённых строк без изменения GitHub workflows.
4. **Запасная новость:** GitHub меняет notification subscriptions с 01.12.2026: routine activity больше не отменяет ручной unsubscribe, а reasons получают стабильный приоритет. Проверить собственные filters, не меняя аккаунт.

## Что выяснили

### 1. Прямой угол: regression workflow заканчивается восстановлением

**Факт:** 19.11.2026 OpenAI описал Performance Factory. Regression Workflow проходит `needs investigation → root caused → fix proposed → resolved`; после deployment отдельный agent turn проверяет возврат performance к baseline. [OpenAI](https://openai.com/index/how-openai-performance-factory-keeps-chatgpt-fast/).

**Факт:** если recovery частичное, исходный regression закрывается, а оставшееся замедление становится новой задачей. Если улучшения нет, задача возвращается на investigation.

**Факт:** состояние и findings хранятся в task вне контекста одного agent turn. Subscriptions пробуждают задачу после review или deployment вместо непрерывной работы агента.

**Оценка:** практический ролик должен показать не общий agent runtime из №25, а именно performance acceptance: baseline → diagnosis → counterfactual review → human approval → recovery check.

**Догадка:** отдельный статус `recovering` поможет не называть задачу решённой между merge и подтверждённым восстановлением. Это предложение для toy implementation, не цитата OpenAI.

### 2. Авторы и люди: инженеру нужен decision, а не стена текста

**Факт:** авторы материала — Okay Zed и Cyrus Forbes. Инженеры задают workflows и prompts, review pull request и принимают архитектурные trade-offs; agents выполняют отдельные шаги.

**Факт:** OpenAI выделил проблему внимания: agents способны исследовать больше regressions, чем команда успевает читать. Поэтому связанные incidents группируются, ранжируются по impact и оформляются в короткий evidence report.

**Факт:** отдельно оцениваются качество investigation и полезность summary для инженера. Backtests против старых incidents скрывают incident writeup, saved memories и результаты предыдущих runs, чтобы не подсмотреть ответ.

**Оценка:** toy report должен содержать только affected metric, время начала, evidence за/против, uncertainty и следующий decision. Большой красивый journal без этих полей не считается результатом.

### 3. Жалобы и неудачи: первая правдоподобная причина часто неверна

**Факт:** ранние agents останавливались на первом plausible explanation, и часть diagnoses оказывалась неверной. OpenAI добавил отдельный adversarial review, который проверяет assumptions и counterfactuals.

**Факт:** в опубликованном примере diagnosis про image downloads не объяснял продолжающиеся failures после восстановления file-location service. Reviewer вернул investigation в работу.

**Факт:** fixes оказались сложнее diagnosis: агент может предложить избыточное изменение или создать новую проблему. Cache, например, ускоряет ответ, но добавляет stale-data trade-off.

**Ограничение:** показатели более тысячи investigations, сотни root-caused cases и ручная оценка стала root-cause suggestions опубликованы только OpenAI. Независимой проверки нет — **только один источник**, поэтому конкретные числа не переносятся в сценарий.

**Оценка:** демо обязано дать reviewer контрольную группу. Если предполагаемый deploy совпал по времени, но unaffected requests тоже замедлились, причинность не доказана.

### 4. Деньги: дешевле проверять ожидание и внимание, а не держать агента включённым

**Факт:** subscriptions позволяют задаче ждать человека или deployment без постоянно работающего agent turn. Service identity ограничивает permissions и показывает, какие actions принадлежат agents.

**Факт:** OpenAI запускает отдельную проверку собственных agent logs: broken profiler или missing permission может скрыться за уверенным final report. Повторяющийся tool failure становится self-repair task с human review.

**Оценка:** стоимость надо считать по принятому recovery: investigation turns, adversarial review, failed tools, человеческое review и повторное investigation. Не выдумывать экономию по количеству автоматических задач.

**Догадка:** на маленьком проекте один scheduled regression fixture может быть полезнее постоянной agent factory. Это редакционная гипотеза, зависящая от частоты incidents и цены ручного разбора.

### 5. Новость: неверный coverage format теперь ломает upload step

**Факт:** 23.11.2026 GitHub объявил, что `actions/upload-code-coverage` проверяет Cobertura XML. При другом формате step падает с сообщением `This file is not a Cobertura XML report`. [Changelog](https://github.blog/changelog/2026-11-23-code-coverage-uploads-now-flag-invalid-report-formats).

**Факт:** раньше такой upload мог выглядеть успешным, но coverage не появлялся в pull request. Теперь проблема видна в Actions log с инструкцией произвести или сконвертировать Cobertura XML.

**Факт:** официальная setup-документация подтверждает требование Cobertura XML для manual setup. Для Python пример — `pytest --cov=. --cov-report=xml`; для JavaScript — `nyc report --reporter=cobertura`. [GitHub Docs](https://docs.github.com/enterprise-cloud@latest/code-security/how-tos/maintain-quality-code/set-up-code-coverage).

**Факт:** action repository подтверждает `fail-on-error: true` по умолчанию. При `false` ошибка остаётся annotation, но step завершается успешно. Там же описаны processing timeout и permissions `code-quality: write`. [Action README](https://github.com/actions/upload-code-coverage).

**Ограничение:** changelog, docs и action принадлежат GitHub; независимого внешнего воспроизведения нового поведения не найдено — **только один источник**. Локальный toy preflight не заменяет проверку настоящего action.

### 6. Люди, жалобы и деньги: зелёный job ещё не означает защиту diff

**Факт:** для валидных Cobertura reports GitHub стал пропускать отдельные строки без usable line number или hit count вместо отклонения всего report. Незначительные structural issues также стали менее строгими.

**Факт:** Restrict code coverage не ждёт завершения ожидаемых uploads. Чтобы merge не прошёл раньше результатов, каждый expected coverage status check нужно сделать required. [Coverage rule](https://docs.github.com/en/enterprise-cloud@latest/code-security/how-tos/maintain-quality-code/restrict-code-coverage).

**Факт:** документация предлагает сначала ruleset `Evaluate`, затем `Active`, чтобы откалибровать thresholds без блокировки merges.

**Оценка:** практический сюжет — разделить три acceptance: tests прошли, report принят, required checks завершены. Один зелёный tests badge не закрывает остальные.

**Догадка:** fail-fast на формате сократит скрытые ручные поиски пропавшего coverage, но `fail-on-error: false` и skip-режимы всё равно требуют проверки logs. Последнее — ожидание для теста, не обещанный эффект.

### 7. Запасная идея: сравнивать harness только на matched pairs

**Факт:** 17.11.2026 GitHub Copilot benchmarks добавил Harnesses view: Copilot CLI, Claude Code и Codex CLI сравниваются при одинаковых model и medium reasoning effort. [Changelog](https://github.blog/changelog/2026-11-17-github-copilot-benchmarks-site-adds-harness-comparisons).

**Факт:** view показывает resolution rate, mean cost per task и run-to-run variation. Unmatched results и Copilot-only configurations исключаются, а paired differences получают approximate bootstrap intervals.

**Ограничение:** конкретные leaderboard-результаты и интервалы здесь не используются: публичный сайт не вернул читаемые данные через доступный fetch, поэтому **только один источник** для описания методики и никаких числовых выводов.

**Оценка:** запасная тема — собственная matched-pair table без платных запусков. Одинаковая модель, задача, effort и acceptance; отдельно cost, variance и следы recovery.

### 8. Запасная новость: subscriptions перестают быть неожиданными

**Факт:** GitHub объявил rollout с 01.12.2026 примерно на неделю. Comment, review или state change после ручного unsubscribe больше не подписывают заново; mention, assignment и review request по-прежнему могут это сделать. [24.11.2026](https://github.blog/changelog/2026-11-24-more-predictable-notifications-on-github-com).

**Факт:** team-mention учитывает актуальное membership. Subscriptions page покажет только ручные subscriptions, а email headers будут содержать все notification reasons.

**Ограничение:** дата и rollout rules опубликованы GitHub, независимой проверки поведения у разных пользователей пока нет — **только один источник**. Во время rollout поведение может различаться.

**Оценка:** запасной практический сюжет — audit filters по `reason` перед изменением приоритетов. Никаких аккаунтных изменений в этом цикле.

## Ролики

| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| **Performance Factory: adversarial diagnosis + recovery** | 19.11 | Toy incident и контрольная группа | Reviewer опровергает красивую причину, а merge ещё не закрывает regression | Видна разница между plausible story и доказанным recovery | **Основная, №28** |
| Matched harness comparison | 17.11 | Paired table | Одна модель, разные harnesses | Отделяет harness от модели и показывает variance | Запасная; без leaderboard-цифр |
| **Cobertura upload fail-fast** | 23.11 | Локальный report preflight | Зелёный upload был, coverage не было | Конкретная скрытая CI-поломка и понятный fix | **Основная новость, №29** |
| Predictable notifications | 24.11 | Filter audit | Ручной unsubscribe наконец сохраняется | Практично для нагруженного GitHub workflow | Запасная новость |
| Agent runtime/evidence acceptance | 18–24.11 | Уже №16 и №25 | Общие states и final checks уже заняты | Новый угол только recovery и counterfactual | Не дублировать |
| LLM benchmark на своём железе | 18.11 | Уже №21 | PP/TG и Iris Xe уже разобраны | Тяжёлые модели не нужны этому циклу | — |

## Конкуренты / игроки

| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| OpenAI Performance Factory | Stateful regression workflows и adversarial review | Внутренняя система; публичной цены нет | Recovery после deployment и evals прошлых incidents | Масштабные показатели только одного источника |
| GitHub Copilot benchmarks | Model и harness views | Публичный preview; стоимость runs не указана | Matched pairs, cost и variation | Нельзя переносить leaderboard на свой workflow |
| GitHub Code Quality | Cobertura upload и PR coverage | Зависит от плана; automatic workflow generation заявлен без дополнительной платы | Fail-fast, processing status и required checks | Skip/continue режимы и ожидание uploads требуют настройки |
| Cobertura-compatible tools | Генерация XML из tests | Зависит от существующего toolchain | Один поддерживаемый формат для разных языков | Нужна конвертация из LCOV и проверка line mapping |
| GitHub Notifications | Subscription reasons и filters | Включено в платформу | Более предсказуемые unsubscribe и team mentions | Rollout и изменённые reasons могут затронуть filters |

## Что говорят люди

- **OpenAI:** ранние agents останавливались на первом plausible diagnosis; отдельный reviewer должен пытаться его опровергнуть. [Источник](https://openai.com/index/how-openai-performance-factory-keeps-chatgpt-fast/).
- **OpenAI:** инженеры не должны восстанавливать смысл из wall of text; findings группируются по impact и evidence. Там же.
- **GitHub:** раньше unsupported report мог загрузиться без явной ошибки, но coverage не появлялся; теперь step выдаёт явную ошибку. [Источник](https://github.blog/changelog/2026-11-23-code-coverage-uploads-now-flag-invalid-report-formats).
- **GitHub Docs:** coverage rule не ждёт ожидаемые uploads, поэтому соответствующие status checks должны быть required. [Источник](https://docs.github.com/en/enterprise-cloud@latest/code-security/how-tos/maintain-quality-code/restrict-code-coverage).
- **RU-контекст:** прямых свежих русскоязычных разборов Performance Factory и нового upload behavior через доступный поиск не найдено. Практический RU-угол — собственные toy incident и Cobertura preflight без выдуманных русскоязычных ссылок.

## Дыры и проверки перед записью

- Для №28 использовать только toy metrics и статические investigation/reviewer transcripts. Не заявлять запуск Codex или настоящей Performance Factory.
- Заранее заложить две причины: совпадающий по времени deploy и фактическое изменение внешней зависимости. Результат reviewer не предрешать в речи.
- Проверить affected и control requests, reopen после неверного diagnosis, human approval и baseline recovery после fake fix.
- Не переносить опубликованные OpenAI количества investigations и accuracy: только один источник.
- Для №29 использовать безобидные локальные LCOV, JSON и минимальный Cobertura XML. Не менять настоящие GitHub workflows и branch rules.
- Записать фактические exit codes для wrong format, valid XML, malformed XML и частично плохих line entries.
- Отдельно проверить `fail-on-error`, skip-режимы и required checks по документации; toy preflight не доказывает поведение GitHub API.
- Не запускать тяжёлые модели на 16 ГБ RAM и Iris Xe: обе демонстрации детерминированные и лёгкие.
- Просмотры и удержание чужих YouTube-роликов не проверялись; выбор тем — редакционная оценка.

## Решение для orsofey-scenarist

### Основная западная идея

**Название:** «Агент нашёл причину тормозов. Второй проверяет её на опровержение».
**Крючок:** plausible diagnosis не проходит контрольный counterfactual, а фактический verdict подставляется после toy test.
**Петля:** regression → investigation → adversarial review → human approval → подтверждённый recovery, а не просто merged fix.
**Файлы:** `scenariy-28-performance-recovery-adversarial-review.{json,docx}`, `scenariy-28-suflyor.txt`.

### Запасная идея

**Название:** «Одна модель, три harness: почему результаты всё равно разные».
**Условие:** только matched models/effort, общий acceptance, cost и run-to-run variation; никаких чужих leaderboard-выводов.

### Основная новость

**Название:** «Coverage пропал без ошибки. Теперь неверный формат роняет CI».
**Крючок:** LCOV и Cobertura проходят через toy upload preflight; фактические exit codes показываются сразу.
**Петля:** tests → формат report → upload processing → required checks; финал различает зелёный tests и защищённый merge.
**Файлы:** `scenariy-29-cobertura-upload-fail-fast.{json,docx}`, `scenariy-29-suflyor.txt`.

### Запасная новость

**Название:** «GitHub меняет подписки: почему твои notification filters могут измениться».
**Условие:** только чтение правил и аудит собственных filters; аккаунт не менять.

## Источники

1. [OpenAI — Performance Factory](https://openai.com/index/how-openai-performance-factory-keeps-chatgpt-fast/) — 19.11.2026, workflow, failures, evals и recovery; все метрики только один источник.
2. [GitHub — Code coverage invalid formats](https://github.blog/changelog/2026-11-23-code-coverage-uploads-now-flag-invalid-report-formats) — 23.11.2026, новое fail-fast поведение.
3. [GitHub Docs — Set up code coverage](https://docs.github.com/enterprise-cloud@latest/code-security/how-tos/maintain-quality-code/set-up-code-coverage) — Cobertura examples и workflow requirements.
4. [GitHub Actions — upload-code-coverage](https://github.com/actions/upload-code-coverage) — `fail-on-error`, processing, permissions и skip-режимы.
5. [GitHub Docs — Restrict code coverage](https://docs.github.com/en/enterprise-cloud@latest/code-security/how-tos/maintain-quality-code/restrict-code-coverage) — required checks и Evaluate mode.
6. [GitHub — Harness comparisons](https://github.blog/changelog/2026-11-17-github-copilot-benchmarks-site-adds-harness-comparisons) — 17.11.2026, matched-pair методика.
7. [GitHub — Predictable notifications](https://github.blog/changelog/2026-11-24-more-predictable-notifications-on-github-com) — 24.11.2026, rollout и reasons.
