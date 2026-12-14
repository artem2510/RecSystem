# Архітектура

Матеріал до підрозділів 2.3 і 2.4. Діаграми Mermaid відображаються в GitLab; для записки їх експортують у SVG або PNG
(mermaid.live) чи перемальовують у draw.io.

## 1. Рівень контексту (C4, System Context)

```mermaid
flowchart TB
    user(["Користувач<br/>обирає фільм під настрій"])
    admin(["Адміністратор<br/>модерує каталог і користувачів"])
    sys["<b>Ракурс</b><br/>рекомендаційна вебсистема"]
    tmdb["TMDB<br/>метадані, постери,<br/>сервіси перегляду (JustWatch)"]
    ml["MovieLens<br/>відкритий набір оцінок"]
    pay["Платіжний сервіс<br/>(зараз — тестовий режим)"]
    user -->|"отримує добірку, оцінює, HTTPS"| sys
    admin -->|"керує, HTTPS"| sys
    sys -->|"збір метаданих, REST, одноразово"| tmdb
    user -.->|"завантажує постери"| tmdb
    sys -->|"де подивитися, REST, кеш на добу"| tmdb
    sys -->|"початкове завантаження, CSV"| ml
    sys <-->|"оплата та сповіщення з підписом HMAC"| pay
```

## 2. Рівень контейнерів (C4, Container)

```mermaid
flowchart TB
    user(["Користувач / адміністратор"])
    subgraph compose["Docker Compose"]
        web["<b>web</b> — nginx<br/>статичний застосунок React, проксі /api"]
        api["<b>api</b> — FastAPI, uvicorn<br/>REST API та моделі в пам'яті"]
        db[("<b>db</b> — PostgreSQL 16<br/>користувачі, оцінки, платежі")]
        vol[["томи: дані MovieLens,<br/>модель Sentence-BERT"]]
    end
    pipe["Пайплайн даних<br/>download → features → seed → evaluate"]
    user -->|"HTTP :8080"| web
    web -->|"HTTP, JSON"| api
    api -->|"SQL"| db
    api --- vol
    pipe -->|"ознаки .npz, каталог .json"| api
    pipe -->|"початкове заповнення"| db
```

Під час розробки замість PostgreSQL використовується SQLite, а замість nginx — сервер Vite.

## 3. Рівень компонентів сервера (C4, Component)

```mermaid
flowchart TB
    subgraph http["Рівень HTTP — app/api, app/core"]
        mw["Проміжні обробники<br/>заголовки безпеки, межа паралельності"]
        routers["Маршрути<br/>auth · catalog · recommendations · interactions<br/>insights · billing · admin"]
        deps["Залежності<br/>поточний користувач, перевірка ролі"]
    end
    subgraph srv["Рівень бізнес-логіки — app/services"]
        engine["engine<br/>формування добірки"]
        state["state<br/>навчання та стан моделей"]
        analytics["analytics<br/>модель користувача"]
        signals["signals<br/>сигнали користувача"]
        billing["billing<br/>тарифи, платежі, підписки"]
    end
    subgraph mlg["Рівень моделей — app/ml (без залежності від БД і HTTP)"]
        hybrid["hybrid<br/>ваги, ранжування, MMR"]
        mf["mf<br/>iALS, Biased MF"]
        emo["emotions · context_classifier"]
        text["sbert · text"]
        xai["explain · user_model · metrics"]
    end
    orm["models — ORM"]
    db[("База даних")]
    mw --> routers --> deps
    routers --> engine & analytics & billing & signals
    engine --> state
    engine --> hybrid & emo & xai
    state --> mf
    emo --> text
    state & signals & analytics & billing --> orm --> db
```

Залежності спрямовані в один бік: HTTP → бізнес-логіка → моделі. Пакет `app/ml` працює лише з масивами NumPy, тому його
однаково використовують сервер, пайплайн експериментів і модульні тести.

### Чому модульний моноліт

Методичка оцінює складність системи вище для розподілених рішень. Тут обрано шаруватий моноліт з окремими контейнерами, бо:

* усі моделі й ознаки займають менше ніж 300 МБ, а добірка обчислюється за десятки мілісекунд; виклик між сервісами лише додав би затримку;
* навчання триває ~3 с, тому черга повідомлень і окремий сервіс навчання не мають що розвантажувати;
* один розробник і одна команда розгортання.

У порівнянні архітектур [38] моноліт так само доцільний для невеликого навантаження на одній машині. Межі для майбутнього поділу
вже є: `state.build_state` можна винести в окремий процес навчання, а `PaymentProvider` — в окремий сервіс.

### Патерни

| Патерн | Де | Навіщо |
|---|---|---|
| Стратегія | `PaymentProvider` → `SandboxProvider` | зміна платіжного сервісу без змін у бізнес-логіці |
| Впровадження залежностей | `Depends(get_db)`, `require_admin` | підміна в тестах, єдина перевірка прав |
| Незмінна заміна стану | `engine.state = build_state(...)` | запити не бачать напівоновленої моделі |
| Спрощений режим | класифікатор і пошук без SBERT | система працює без великої моделі |
| Кеш із часом життя | `WatchProviders` | одна відповідь TMDB на добу для всіх країн; після збою — повтор через 5 хв, а не на кожен запит |

## 4. Послідовність: добірка за описом настрою (UML Sequence)

```mermaid
sequenceDiagram
    actor U as Користувач
    participant W as Вебзастосунок
    participant A as API recommendations
    participant B as billing
    participant E as engine
    participant D as База даних
    U->>W: «втомився, хочеться теплого»
    W->>A: GET /recommendations?query=…
    A->>D: перевірити токен і стан акаунта
    A->>B: права за тарифом
    B->>D: підписка, кількість описів за день
    alt ліміт вичерпано
        A-->>W: 402, пропозиція Premium
    else дозволено
        A->>E: classify_context(текст)
        E-->>A: намір, упевненість, жанри
        A->>D: сигнали користувача
        A->>E: recommend(сигнали, намір)
        Note over E: адаптивні ваги → r̂ → фільтри → MMR → пояснення
        E-->>A: список із внесками складових
        A->>D: записати видачу в журнал
        A-->>W: 200, добірка
        W-->>U: картки з поясненнями
    end
```

## 5. Послідовність: оплата підписки

```mermaid
sequenceDiagram
    actor U as Користувач
    participant W as Вебзастосунок
    participant A as API billing
    participant P as Платіжний сервіс
    participant D as База даних
    U->>W: обрати тариф
    W->>A: POST /me/subscription/checkout
    A->>D: платіж, стан pending
    A-->>W: адреса оплати
    U->>P: підтвердити оплату
    P->>A: POST /billing/webhook, підпис HMAC
    A->>A: перевірити підпис і суму
    alt платіж уже оброблено
        A-->>P: 200, без змін
    else перше сповіщення
        A->>D: одна транзакція: paid + продовження підписки
        A-->>P: 200
    end
    W->>A: GET /me/subscription
    A-->>W: Premium активний
```

У тестовому режимі роль платіжного сервісу виконує `SandboxProvider`: підписане сповіщення формується після кнопки «Підтвердити тестову оплату».

## 6. Модель даних

```mermaid
erDiagram
    USER ||--o{ RATING : "ставить"
    MOVIE ||--o{ RATING : "отримує"
    USER ||--o{ USER_PREFERENCE : "обирає"
    GENRE ||--o{ USER_PREFERENCE : ""
    MOVIE ||--o{ MOVIE_GENRE : ""
    GENRE ||--o{ MOVIE_GENRE : ""
    MOVIE ||--o{ MOVIE_EMOTION : "має"
    EMOTION_TAG ||--o{ MOVIE_EMOTION : ""
    USER ||--o{ WATCHLIST : "планує"
    MOVIE ||--o{ WATCHLIST : ""
    USER ||--o{ HIDDEN_MOVIE : "приховує"
    MOVIE ||--o{ HIDDEN_MOVIE : ""
    USER ||--o{ INTERACTION_EVENT : "створює"
    MOVIE |o--o{ INTERACTION_EVENT : ""
    USER ||--o{ RECOMMENDATION_LOG : "отримує"
    RECOMMENDATION_LOG |o--o{ INTERACTION_EVENT : ""
    USER ||--o| SUBSCRIPTION : "має"
    USER ||--o{ PAYMENT : "здійснює"
    USER |o--o{ ADMIN_ACTION : "виконує"

    USER { int id PK
        string email UK
        string password_hash
        string role
        bool is_active
        bool is_community
        string taste_code UK }
    MOVIE { int id PK
        int tmdb_id UK
        string title
        int release_year
        bool is_published }
    RATING { int id PK
        int user_id FK
        int movie_id FK
        float rating_value }
    MOVIE_EMOTION { int movie_id PK
        int tag_id PK
        float strength_score }
    RECOMMENDATION_LOG { int id PK
        int user_id FK
        string context
        json weights
        json items
        float latency_ms }
    SUBSCRIPTION { int user_id PK
        string plan_code
        datetime current_period_end
        bool auto_renew }
    PAYMENT { string id PK
        int user_id FK
        int amount
        string status }
```

Повний опис полів — у [models.py](../backend/app/models.py), зміни схеми — у [migrations](../backend/migrations).

**Нормалізація.** Зв'язки «багато до багатьох» винесено в окремі таблиці, неключові атрибути залежать лише від ключа своєї
таблиці (3НФ). Свідомі відступи: `directors`, `cast`, `keywords` у MOVIE та `weights`, `items` у RECOMMENDATION_LOG зберігаються як JSON. Перші три
лише показуються і ніколи не з'єднуються з іншими таблицями; журнал є незмінним знімком видачі.

**Цілісність.** Унікальна пара (user_id, movie_id) в RATING; перевірка діапазону оцінки 0,5–5, суми й стану платежу; каскадне
видалення даних користувача. Під час одночасного оцінювання конфлікт унікальності перехоплюється, і запис оновлюється повторно.

## 7. Взаємне блокування, виявлене навантажувальним тестом

Перший запуск сценарію Spike дав 84 % помилок. Причина: запит утримував з'єднання з БД від авторизації до кінця відповіді. Коли запитів
ставало більше, ніж з'єднань у пулі, усі робочі потоки чекали на з'єднання, а запити, що вже їх мали, не отримували потоку для
завершення.

Виправлення: пул збільшено до 20 з'єднань, а `ConcurrencyLimitMiddleware` впускає не більше запитів, ніж розмір пулу; решта чекає в черзі
циклу подій, не займаючи потоків. Після цього всі сценарії проходять без помилок, а поведінку захищено тестом
`test_concurrency_never_exceeds_limit`.

## 8. Масштабування

| Обмеження зараз | Коли заважатиме | Рішення |
|---|---|---|
| Один процес, ~95 запитів/с | понад ~100 активних користувачів одночасно | кілька процесів або контейнерів за nginx |
| Обмеження спроб входу в пам'яті процесу | кілька процесів | спільне сховище, наприклад Redis |
| Перенавчання всередині процесу | кілька процесів, великі дані | окремий процес навчання, спільне сховище моделей |
| Повний перебір каталогу | сотні тисяч фільмів | наближений пошук сусідів, двоетапне ранжування |
