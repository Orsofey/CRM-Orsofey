# Исследование: западные идеи и свежие новости — цикл 30.11.2026, 15:06 МСК

**Вопрос:** какие новые западные идеи и проверенные новости можно превратить в практические ролики Orsofey, не повторяя сценарии 02–33.
**Дата:** 30.11.2026, 15:06 МСК. Идеи — 30–90 дней; новости — 23–30.11.2026.
**Уверенность:** высокая по опубликованным возможностям и ограничениям, средняя по выбору формата. Платные evals, CRM-записи, email и внешние agent runs не выполнялись.

## Короткий ответ

1. **Основная западная идея:** GitHub Copilot Evals сохраняет realistic task, ожидаемый результат и траекторию агента, чтобы сравнивать behavior после изменения skill/MCP. Демонстрация — два saved runs одной задачи с разными outcomes, costs и execution effects.
2. **Запасная идея:** Research acceleration остаётся jagged: agents лучше справляются с monitoring/analysis, чем с build/inference environments. Сравнивать задачи по типу и сохранять human review, а не выводить автономность по одному успешному запуску.
3. **Основная новость:** Clay переносит CRM context в Codex/ChatGPT и распределяет задачи между моделями по сложности и стоимости. Демонстрация — toy CRM с fake prospects, source-backed play и human approval перед внешним действием.
4. **Запасная новость:** Richpanel разделяет дорогую настройку procedures и дешёвые frontline conversations. Проверять cost/intelligence на accepted resolution, а не обещать опубликованные automation rates.

## Что выяснили

### 1. Прямой угол: eval проверяет результат и путь агента

**Факт:** 17.11.2026 GitHub выпустил Copilot Evals в public preview. Eval задаёт realistic task, хороший результат и проверку того, как агент его получил. [Changelog](https://github.blog/changelog/2026-11-17-github-copilot-evals-is-now-in-public-preview).

**Факт:** saved runs можно сравнивать после изменения skill, custom agent или MCP. Repository содержит create/review/improve/run/compare/setup, `/eval`, Canvas и MCP server. [GitHub Evals](https://github.com/github/evals).

**Факт:** file validation и чтение saved results не вызывают модель. Run требует approval с disclosed execution effects и token/credit costs.

**Оценка:** практический формат — один маленький fixture с input files, expected evidence, запрещёнными side effects и двумя сохранёнными outcomes. Это отличается от AI-review из №20: проверяется customization целиком, включая tool path.

### 2. Авторы и люди: run approval — часть методики, не формальность

**Факт:** execution scripts, tools, custom graders и AI judges могут выполнять код и тратить credits под обычными local permissions. Поэтому запуск начинается с review.

**Факт:** saved results остаются локально в `.copilot/evals/results`; перед sharing их нужно проверить. Standalone telemetry можно отключить, но saved results не экспортируются как product analytics.

**Факт:** MCP runtime tools требуют host form approval перед commands, graders или models. Read tools и saved-run comparison работают без model calls.

**Оценка:** в сценарии нужно показать disclosure до запуска: task, model, tools, file writes и ожидаемая стоимость. Иначе eval повторяет проблемы неограниченного agent runtime.

### 3. Жалобы и неудачи: один пройденный ответ не доказывает customization

**Факт:** GitHub прямо предупреждает, что AI output меняется между runs, а passing check не гарантирует правильность каждого следующего результата.

**Факт:** OpenAI в Research acceleration описывает неоднородность задач: monitoring и analysis отличаются по success от build и inference environments. [18.11.2026](https://openai.com/index/research-acceleration-jagged-frontier/).

**Факт:** интервью researchers включают rabbit-holes, лишние steps, неверные assumptions и непригодные artifacts. Предлагаемый рабочий приём — сначала один результат с human review, затем остальные.

**Ограничение:** опубликованные OpenAI проценты, стоимость и скорость — **только один источник**, внутренние измерения компании. В сценарий они не переносятся.

**Оценка:** saved run должен хранить не только pass/fail, но и failed check, tool error, unexpected write и причину следующего изменения.

### 4. Деньги: сравнивать нужно цену принятого behavior

**Факт:** run и grader test раскрывают token/credit costs перед запуском. Это позволяет сравнивать не только прохождение, но и цену новой версии customization.

**Факт:** OpenAI также показывает рост agent usage и concurrency, но отмечает, что activity metrics не равны research progress. Lines of code и число experiments сами по себе не доказывают улучшение capabilities.

**Оценка:** хорошая карточка результата — accepted checks, total cost, execution effects и следующая итерация. Дорогой run с ложным pass не выигрывает у более дешёвого с честным fail.

**Догадка:** повторяемые small evals дешевле обнаруживают регрессию, чем большой benchmark после релиза. Это инженерная гипотеза, не измеренный эффект GitHub.

### 5. Новость: Clay переносит CRM context в привычный agent surface

**Факт:** 24.11.2026 Clay описал Codex integration для go-to-market plays и ChatGPT plugin для account/deal research. Собственные и public datasets объединяются в контекст пользователя. [Customer story](https://openai.com/business/customer-stories/clay-plugins-openai).

**Факт:** модели распределяются по задаче: основная для plays, более сильная для сложных задач, более экономичная для cost-sensitive work. Общий Responses API сохраняет один interface для разных ценовых уровней.

**Факт:** Jeff Barg описывает engineering loop: code, tests, test execution, запись результата и upload в PR. Это пример evidence handoff, а не доказательство кода одним текстом.

**Оценка:** практическая демонстрация — toy CRM: qualification criteria, source links, routing, draft play и обязательный human approval перед сообщением или update.

### 6. Люди, жалобы и деньги: больше данных не означает полезный pitch

**Факт:** Clay исходит из проблемы, что sales reps могут иметь много prospect data, но не понимать, что важно для конкретного предложения.

**Факт:** модели используются для research, qualification, enrichment и signal detection, а также для построения workflow и координации других agents.

**Ограничение:** customer story не даёт независимого измерения conversion или эффекта моделей — **только один источник**. Нельзя обещать рост продаж.

**Оценка:** toy CRM должен специально содержать шум: устаревший контакт, противоречивую запись и лишний field. Agent обязан показать источник и неуверенность, а не просто уверенно составить pitch.

**Догадка:** дешёвый routing подойдёт для повторяющейся qualification, а сложный inconsistent deal потребует другого review. Это проверяется на размеченных fixtures, не на соответствии названиям моделей.

### 7. Запасная идея: jagged uplift зависит от типа задачи

**Факт:** OpenAI разделяет agents по O*NET AI R&D taxonomy: Communicate и Analyze имеют другой профиль успеха, чем Build. Monitoring runs также отличается от inference/serving и evaluation environments.

**Факт:** researchers продолжают создавать ключевые идеи сами; модели помогают реализовывать и проверять их. Отдельные примеры показывают идеи, возникшие в разговоре с Codex, но это не общий вывод об автономном research taste.

**Оценка:** запасной сюжет — таблица собственных задач по типам: scan, analyze, build, verify. Для каждой фиксировать autonomy, rework и acceptance, а не одну метрику «агент справился».

### 8. Запасная новость: дорогая настройка и дешёвые разговоры

**Факт:** 23.11.2026 Richpanel описал Boss AI, который пишет procedures и определяет tool calls для frontline, copilot и QA agents. Для настройки используются более точные модели, для массовых conversations — более экономичные. [Customer story](https://openai.com/business/customer-stories/richpanel-ai-customer-support).

**Факт:** CEO подчёркивает, что intelligence перестаёт быть единственным bottleneck: нужны tools и procedures, часть которых раньше не была записана.

**Ограничение:** automation guarantee, deployments и satisfaction claims — **только один источник**, без независимой проверки. В сценарий они не переносятся.

**Оценка:** запасной сюжет — toy support procedure: setup review отдельно, frontline cost отдельно, accepted resolution и handoff человеку вместе.

## Ролики

| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| **Copilot Evals: saved-run comparison** | 17.11 | Два saved runs | Новая версия skill прошла текст, но сломала tool behavior | Видна цена regression и execution effects | **Основная, №34** |
| Jagged research acceleration | 18.11 | Task-type table | Monitoring успешен, build требует переделки | Противодействует универсальным обещаниям автономности | Запасная; metrics одного источника |
| **Clay: CRM context и model routing** | 24.11 | Toy CRM play | Шумный deal даёт неверный pitch без source checks | Практический routing и human approval | **Основная новость, №35** |
| Richpanel procedures | 23.11 | Setup/frontline split | Дорогая настройка, дешёвый разговор | Понятная модель стоимости support | Запасная новость |
| AI-review/golden set | 18.11 | Уже №20 | Общая оценка качества занята | Здесь именно customization и saved trajectory | Не дублировать |
| Acceptance/evidence | 16–28.11 | Уже №16, №25, №28 | Общие acceptance уже были | В Clay только CRM context и routing | — |

## Конкуренты / игроки

| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| GitHub Copilot Evals | Repeatable customization tests | Runs и graders тратят credits | Result, trajectory, saved comparisons и approvals | Variability, execution effects, passing не гарантия |
| OpenAI Research acceleration | Task-level uplift measurements | Внутренние данные; не цена продукта | Разделение задач и честные failure themes | Метрики одного источника и частичная методика |
| Clay | CRM enrichment и go-to-market agents | Зависит от usage и модели | Context в привычном surface и model routing | Нет независимого conversion evidence |
| Richpanel | Support procedures и agents | Setup и per-conversation costs | Разделение дорогой настройки и массовых ответов | Claims одного customer story |
| Human review | Domain judgment и approval | Время специалиста | Контроль качества и внешних действий | Не масштабируется автоматически |

## Что говорят люди

- **GitHub:** один хороший ответ не показывает, что customization продолжит работать после изменений. [Источник](https://github.blog/changelog/2026-11-17-github-copilot-evals-is-now-in-public-preview).
- **OpenAI researchers:** полезнее сначала получить один результат, отредактировать его, затем запускать остальные. [Источник](https://openai.com/index/research-acceleration-jagged-frontier/).
- **Jeff Barg, Clay:** общий API позволяет выбирать intelligence и cost под задачу. [Источник](https://openai.com/business/customer-stories/clay-plugins-openai).
- **Amit RG, Richpanel:** intelligence больше не единственный bottleneck — нужны tools и procedures. [Источник](https://openai.com/business/customer-stories/richpanel-ai-customer-support).
- **RU-контекст:** свежих русскоязычных разборов Copilot Evals и Clay через доступные источники не найдено. Практический RU-угол — saved-run fixture и toy CRM для Orsofey CRM.

## Дыры и проверки перед записью

- Для №34 использовать два статических saved-run reports, не запускать Copilot Evals или платные graders.
- Проверить result, tool path, unexpected writes, cost и изменение behavior после редактирования skill.
- Показать approval до run и отсутствие model calls для compare saved results.
- Для №35 использовать вымышленные CRM records без реальных людей и компаний.
- Включить устаревший контакт, противоречие и неподходящий prospect; не выдумывать conversion.
- Проверить source links, routing decision, uncertainty, human approval и отсутствие external updates.
- Не запускать тяжёлые модели: fixtures лёгкие для 16 ГБ RAM и Iris Xe.
- Просмотры и удержание чужих YouTube-роликов не проверялись; выбор тем — редакционная оценка.

## Решение для orsofey-scenarist

### Основная западная идея

**Название:** «Skill отвечает красиво. Copilot Evals проверяет, что он делает».
**Крючок:** один run проходит, другой ломает tool behavior и записывает лишнее.
**Петля:** fixture → run → compare → исправление → новый saved run с теми же проверками.
**Файлы:** `scenariy-34-copilot-evals-saved-runs.{json,docx}`, `scenariy-34-suflyor.txt`.

### Запасная идея

**Название:** «Почему агент мониторит хорошо, а код пишет через раз».
**Условие:** task-type scorecard с autonomy, rework и acceptance; не переносить внутренние проценты OpenAI.

### Основная новость

**Название:** «CRM-агент: сначала контекст, потом pitch».
**Крючок:** шумный prospect проходит qualification только после source check и routing.
**Петля:** CRM data → qualification → model/cost routing → human-approved play.
**Файлы:** `scenariy-35-clay-crm-context-routing.{json,docx}`, `scenariy-35-suflyor.txt`.

### Запасная новость

**Название:** «Дорогая настройка, дешёвый ответ: как Richpanel делит стоимость support».
**Условие:** toy procedure и frontline cost card; не повторять automation claims.

## Источники

1. [GitHub — Copilot Evals preview](https://github.blog/changelog/2026-11-17-github-copilot-evals-is-now-in-public-preview) — 17.11.2026, repeatable behavior tests.
2. [GitHub Evals — repository](https://github.com/github/evals) — saved runs, execution effects, costs и privacy.
3. [OpenAI — Research acceleration: The jagged frontier](https://openai.com/index/research-acceleration-jagged-frontier/) — 18.11.2026, task differences и human workflow; metrics только один источник.
4. [OpenAI — Clay plugins](https://openai.com/business/customer-stories/clay-plugins-openai) — 24.11.2026, CRM context и model routing; customer story только один источник.
5. [OpenAI — Richpanel support](https://openai.com/business/customer-stories/richpanel-ai-customer-support) — 23.11.2026, setup/frontline cost split и automation claims только один источник.
