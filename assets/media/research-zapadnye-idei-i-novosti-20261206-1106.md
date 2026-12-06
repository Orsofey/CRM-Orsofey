# Исследование: западный интернет и свежие AI/tech-новости

**Вопрос:** какие западные идеи (30–90 дней) и проверенные новости (1–7 дней) годятся Orsofey для двух сценариев без повторов 60–68.
**Дата:** 06.12.2026 11:06
**Насколько уверен:** средняя — web search недоступен (HTTP 402), часть цифр помечена «оценка»/«один источник». Страницы Google Developers Blog открыты и прочитаны.

## Короткий ответ
Основная идея: full-stack Android-приложение из одного промпта в Google AI Studio (17.11) — Kotlin + Cloud Firestore + Firebase Auth + Firebase AI Logic, публикация в личную библиотеку Google Play без $25-аккаунта разработчика. Демо без выдуманного результата: промпт «workout coach» → Build agent provisions Firestore + Auth → эмулятор с аудио → панель публикации в Play. Запасная: Agent Retrieval managed ingestion — без пайплайна, один API-вызов SearchDocuments, страницы и таймкоды как цитаты (24.11, GCP-only, Public Preview). Основная новость: динамическая кнопка Google Pay (PayerMax, 02.12) — +6.3 % checkout conversion, +3.8 % Payment Success Rate, до 36 % относительного снижения отказов на Android. Один источник (блог Google + цитата PayerMax). Запасная новость: Antigravity в Eclipse Marketplace (03.12) — заголовок+дата со страницы, содержимое поста не открыто.

## Что выяснили
### Full-stack Android-приложение из промпта (Google AI Studio, 17.11)
Суть: Google AI Studio Build agent (Gemini 4 Carbon/Hydrogen) из одного промпта делает production-ready Kotlin Android-приложение: Cloud Firestore с Security Rules, Firebase Authentication (Google Sign-In), Firebase AI Logic (серверные ключи, App Check / Google Fraud Defense). HD-эмулятор с аудио, one-click screenshot → агенту, custom fonts, Android CLI под капотом. Публикация в личную Google Play библиотеку стандартным аккаунтом, без USB debugging и keystore.
Демо без выдуманного результата: промпт «workout coach с Gemini API, аудио-подсказками и Firestore» → агент provisions backend → эмулятор запускается → панель «Publish to personal Play library». Показать порядок, не результат.
Пометка: факт (пост «Build full-stack Android apps with Gemini in Google AI Studio», дата 17.11.2026, страница открыта 06.12). «Free to test on device from Play Store» — из поста, один источник. Качество сгенерированного кода независимо не проверено.

### Agent Retrieval: managed ingestion + SearchDocuments (24.11)
Суть: вместо ручного пайплайна (parse → chunk → embed → vector DB → schema) — data store указывает на Cloud Storage, сервис сам парсит, сегментирует, эмбедит (Gemini Embedding 2). SearchDocuments — один API-вызов, возвращает страницу PDF или таймкод видео как цитату. 18 инвесторских PDF Alphabet → searchable за ~9 минут. 19 минут видео → поиск по кадрам и аудио 0.3–0.5 с на запрос. Public Preview, регионы us-east4 / europe-west4, v1beta REST.
Демо без выдуманного результата: показать data store → importDocuments → один SearchDocuments с pageRange в ответе. Не запускать реальную GCP-учётку.
Пометка: факт (пост «From Files to Cited Answers in One API Call», 24.11.2026, страница открыта). Числа 9 минут / 0.3–0.5 с — из поста, один источник, тестовые данные Google. Managed ingestion бесплатен в Preview, backing Collection — стандартная цена Agent Retrieval.

### Динамическая кнопка Google Pay (PayerMax, 02.12)
Суть: `PayButton` API (Android, Jetpack Compose) и `createButton` API (Web) — динамическая кнопка показывает сохранённую карту (сеть + последние 4 цифры) до тапа. PayerMax (PSP, 150+ стран): +6.3 % checkout conversion, +3.8 % Payment Success Rate. Google Pay данные: до 36 % относительного снижения отказов payment sheet на Android. Компонент сам стилизует, локализует, соблюдает бренд-гайдлайны; векторные иконки и переводы внутри библиотеки.
Пометка: факт (пост «How PayerMax lifted checkout conversion by 6.3 %…», 02.12.2026, страница открыта). Цифры 6.3 % / 3.8 % — цитата Ken (Global Head of Product, PayerMax), один источник. 36 % — «up to» и relative, не absolute; один источник (Google Pay integration data).

### Antigravity в Eclipse Marketplace (03.12) — запасная новость
Суть: Google Antigravity доступен на Eclipse Marketplace — автономные Gemini-агенты внутри Eclipse-воркспейса. Интеграция с Compare editor и terminal command buffers; Java, C/C++, cloud backend. Workspace trust controls, защита uncommitted changes.
Пометка: оценка (заголовок + дата 03.12 со страницы Google Developers Blog; содержимое поста не открыто — один источник). Не повторять №64/№66 (переезд среды/права не переезжают).

## Ролики
| Ролик | Дата | Формат | Крючок | Почему работает (оценка) | Что взять Orsofey |
|---|---|---|---|---|---|
| Full-stack Android app из промпта | 06.12 | демо-глава | «Промпт → приложение → Play» | один промпт заменяет конфигурацию Firebase; честный блок про «личная библиотека, не публичный стор» | не обещать публикацию в публичный Play Store |
| Agent Retrieval без пайплайна | 06.12 | разбор | «Без chunk, без embed, без схемы» | дыра: кто строит ingestion pipeline, тот и чинит цитаты | показывать pageRange в ответе, не «работает» |
| PayerMax: кнопка, которая показывает карту | 06.12 | разбор | «Кнопка знает твою карту до тапа» | 6.3 % — не «быстрее», а сохранённая карта снижает сомнение | не переносить 36 % на все чек-ауты |

## Конкуренты / игроки
| Кто | Что предлагает | Цена | Чем силён | Чем слаб |
|---|---|---|---|---|
| Google AI Studio Build agent | full-stack Kotlin app из промпта | free (тест на устройстве); Firebase после free tier | Firestore + Auth + AI Logic одной кнопкой | личная Play библиотека, не публичный стор; качество кода не проверено |
| Agent Retrieval (Vector Search 2.0) | managed ingestion + SearchDocuments | Preview бесплатно; Collection — стандартная цена | цитаты: страница PDF / таймкод видео | GCP-only, 2 региона, v1beta REST; reranking не для VIDEO |
| PayerMax + Google Pay dynamic button | checkout conversion | не проверено | +6.3 % conversion, +3.8 % PSR (один источник) | 36 % — «up to», relative; не переносить на все интеграции |
| Antigravity Eclipse plugin | Gemini-агенты в Eclipse | не проверено (Pro/Ultra подписка для Antigravity) | workspace trust, Compare editor, terminal buffers | содержимое поста не открыто; один источник |

## Что говорят люди
Прямые цитаты недоступны (web search 402). Единственная цитата — Ken (Global Head of Product, PayerMax) из поста Google: «Every moment of hesitation on the checkout page can mean a lost order… shoppers see their familiar, go-to card before they even click.» Не выдуманы.

## Дыры
- Full-stack Android: «free to test» — из поста Google; реальные лимиты Firebase free tier и AI Studio не проверены. Качество сгенерированного Kotlin-кода независимо не измерено. Публикация — личная библиотека, не публичный Play Store (порог $25-аккаунта остаётся для публичного стора).
- Agent Retrieval: 9 минут / 0.3–0.5 с — числа Google на их же тестовых данных. Public Preview, два региона, v1beta. Reranking не работает для VIDEO. Deletion оставляет backing Collection без force=true.
- PayerMax: 6.3 % / 3.8 % — один источник (блог + цитата PayerMax). 36 % — «up to» и relative, не absolute; baseline не показан. Не переносить на все чек-ауты.
- Antigravity Eclipse: содержимое поста не открыто — только заголовок и дата.
- Локальный запуск на Iris Xe не выполнялся — ни одно из решений не предназначено для 16 ГБ (это облачные/браузерные инструменты; оговорка не требуется, но честно помечено).

## Источники
1. [Google Developers Blog — Build full-stack Android apps with Gemini in Google AI Studio](https://developers.googleblog.com/build-full-stack-android-apps-with-gemini-in-google-ai-studio/) — 17.11.2026; Firestore, Auth, Firebase AI Logic, HD emulator, personal Play library.
2. [Google Developers Blog — From Files to Cited Answers in One API Call](https://developers.googleblog.com/from-files-to-cited-answers-in-one-api-call-managed-ingestion-and-searchdocuments-in-agent-retrieval/) — 24.11.2026; managed ingestion, SearchDocuments, 9 min / 0.3–0.5 s, Public Preview.
3. [Google Developers Blog — How PayerMax lifted checkout conversion by 6.3 %](https://developers.googleblog.com/how-payermax-lifted-checkout-conversion-by-63-and-payment-success-rate-by-38-with-the-dynamic-google-pay-button/) — 02.12.2026; +6.3 % conversion, +3.8 % PSR, up to 36 % relative abandonment reduction.
4. [Google Developers Blog — Bringing Google Antigravity to Your Eclipse IDE!](https://developers.googleblog.com/bringing-google-antigravity-to-your-eclipse-ide/) — 03.12.2026; заголовок+дата, содержимое не открыто.
5. [Google Developers Blog — Gemini 4 Hydrogen: a faster model for general purpose robotics](https://developers.googleblog.com/gemini-hydrogen-for-robotics/) — 17.11.2026; Robotics plugin, ~10 min arm bring-up, AA Robotics 0.1 score 58 (один источник).
6. [niche.md — занятые темы 60–68] — не повторять.

## Решение для сценариста
1. **Основная идея:** full-stack Android-приложение из одного промпта (Google AI Studio, 17.11). Демо: промпт → Build agent provisions Firestore + Auth → эмулятор → панель Play. Не выдумывать результат.
2. **Запасная:** Agent Retrieval managed ingestion — без пайплайна, один SearchDocuments, цитаты со страницами/таймкодами.
3. **Новость:** динамическая кнопка Google Pay (PayerMax, 02.12) — +6.3 % conversion, +3.8 % PSR. Один источник, 36 % — «up to» relative.
4. **Запасная новость:** Antigravity в Eclipse (03.12, заголовок+дата, содержимое не открыто).