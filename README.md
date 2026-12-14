# Ракурс — рекомендаційна система фільмів з аналізом емоційного контексту

Вебзастосунок, що добирає фільми з урахуванням смаку користувача **і того, що йому хочеться саме зараз**. Гібридна модель поєднує
колаборативну фільтрацію, аналіз описів моделлю Sentence-BERT, емоційну відповідність і пріор якості. Ваги складових залежать від того,
скільки система знає про користувача, а кожна рекомендація має пояснення.

Магістерська робота: *«Розробка веборієнтованої рекомендаційної системи з використанням методів машинного навчання та аналізу
емоційного контексту користувача»*, Державний університет «Житомирська політехніка».

## Можливості

| Розділ | Що робить |
|---|---|
| **Підбірка** | персональні рекомендації, 8 намірів або опис настрою своїми словами, пояснення кожного вибору |
| **Онбординг** | вибір жанрів і оцінювання інформативних фільмів для холодного старту |
| **Каталог** | 2 264 фільми, пошук за назвою та змістом, фільтри за жанрами й емоціями |
| **Де подивитися** | легальні сервіси для обраної країни: підписка, оренда, купівля (дані JustWatch через TMDB) |
| **Профіль** | кіно-персона, емоційний відбиток, жанри, карта смаку, зміна ваг моделі |
| **Premium** | «Разом» (підбір для компанії за кодами смаку), режим «Відкриття», пробні 7 днів, тестова оплата, керування підпискою |
| **Акаунт** | експорт і видалення персональних даних |
| **Адміністрування** | користувачі, модерація каталогу, перенавчання моделі, показники, журнал дій |
| **Дослідження** | результати 10 експериментів, навантажувальні тести, пісочниця параметрів |

## Архітектура

```
Браузер ──► web (nginx, React) ──► api (FastAPI + моделі в пам'яті) ──► db (PostgreSQL)
                                          ▲
              пайплайн: MovieLens, TMDB ──┘ ознаки, каталог, результати експериментів
```

* **Сервер:** Python 3.11+, FastAPI, SQLAlchemy 2, Alembic; PostgreSQL або SQLite.
* **ML:** власні реалізації iALS, Biased MF, TF-IDF, softmax-регресії, k-means++, PCA, MMR і метрик на NumPy/SciPy; Sentence-BERT через PyTorch.
* **Клієнт:** React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts.

Діаграми C4, послідовності та ER — у [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Запуск

### Docker

```bash
cp .env.example .env          # задайте SECRET_KEY, POSTGRES_PASSWORD, ADMIN_EMAIL, ADMIN_PASSWORD
docker compose up --build     # http://localhost:8080
```

Перший запуск завантажує дані та мовну модель і триває кілька хвилин. Полегшений варіант без PyTorch: `ML=0`, `SBERT_ENABLED=false` у `.env`.

### Windows без Docker

```bat
setup.bat     :: один раз: середовище, залежності, дані, база
start.bat     :: API та сайт, відкриває браузер
```

### Вручну

```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt -r requirements-ml.txt
cp .env.example .env
python -m pipeline.download && python -m pipeline.seed_db
uvicorn app.main:app --port 8000

cd ../frontend
npm install && npm run dev                            # http://localhost:5173
```

| Адреса | Призначення |
|---|---|
| http://localhost:5173 | сайт |
| http://127.0.0.1:8000/docs | документація API |

**Облікові записи.** Демо: `demo@rakurs.app` / `kino-vechir-2026`, історія синтетична. Адміністратор створюється під час запуску зі змінних `ADMIN_EMAIL` та
`ADMIN_PASSWORD` у `backend/.env`. Оплата працює лише в тестовому режимі.

Міграції схеми застосовуються під час запуску сервера. Нова міграція: `alembic revision --autogenerate -m "опис"`.

> **Windows Smart App Control** може блокувати непідписані бінарні модулі. Тому проєкт не використовує pandas і scikit-learn, а `setup.bat` встановлює
> SQLAlchemy без C-розширень.

## Результати

MovieLens latest-small: 610 користувачів, 81 020 оцінок; параметри обрано на валідаційній частині.

| Метод | Precision@10 | Recall@10 | NDCG@10 | NDCG@10 за 1 оцінки |
|---|---|---|---|---|
| Популярність | 0,106 | 0,104 | 0,134 | **0,289** |
| iALS | **0,209** | **0,255** | **0,269** | 0,183 |
| Гібрид, сталі ваги 0,45/0,35 | 0,131 | 0,139 | 0,166 | 0,151 |
| **Гібрид, адаптивні ваги** | 0,208 | 0,250 | 0,262 | 0,280 |

Адаптивні ваги на 58 % кращі за сталі. Для користувачів з історією гібрид не відрізняється від iALS статистично значуще, а з однією
оцінкою кращий за нього на 53 %. Останній стовпець виміряно в окремому сценарії холодного старту, тому його не слід порівнювати з попереднім.

Під навантаженням 20 користувачів p95 становить 29 мс; один процес витримує близько 95 запитів/с.

## Розробка

```bash
cd backend
flake8 && python -m pytest --cov          # 129 тестів, покриття 95 %
python -m tests.load.run                  # Load, Stress, Spike
python -m pipeline.evaluate               # усі експерименти, ~2 хв

cd frontend
npm run lint && npm run typecheck && npm run build
npm run e2e                               # 7 сценаріїв у браузері
```

| Крок пайплайну | Команда | Результат |
|---|---|---|
| 0 | `python -m pipeline.download` | MovieLens, модель SBERT |
| 1 | `python -m pipeline.fetch_tmdb` | метадані (потрібен `TMDB_API_KEY`) |
| 2 | `python -m pipeline.build_features` | ембединги, емоційні профілі, карта |
| 3 | `python -m pipeline.seed_db --reset` | база даних; **видаляє наявну** |
| 4 | `python -m pipeline.evaluate` | `data/artifacts/evaluation.json` |
| 5 | `python -m pipeline.calibration_report` | `docs/CALIBRATION.md` з останнього запуску |
| 6 | `python -m pipeline.premium_eval` | E11–E12: оцінка «Відкриття» та «Разом», `docs/PREMIUM_EVAL.md` |

Результати кроків 1, 2 і 4 вже є в репозиторії, тому для запуску досить кроків 0 і 3 (без `--reset`).

## Структура

```
backend/
  app/
    api/          маршрути REST
    core/         конфігурація, БД, безпека, проміжні обробники
    ml/           моделі; без залежності від БД та HTTP
    services/     рушій рекомендацій, аналітика, підписки
    models.py     схема БД
  migrations/     міграції Alembic
  pipeline/       збір даних, ознаки, експерименти
  tests/          модульні, інтеграційні та навантажувальні тести
frontend/
  src/            api, components, hooks, lib, pages
  e2e/            сценарії Playwright
docs/
```

## Документація

| Файл | Зміст |
|---|---|
| [SRS.md](docs/SRS.md) | технічне завдання, вимоги та їх перевірка |
| [METHODOLOGY.md](docs/METHODOLOGY.md) | математична модель, алгоритм, експерименти |
| [CALIBRATION.md](docs/CALIBRATION.md) | параметри моделі та результати їх калібрування |
| [PREMIUM_EVAL.md](docs/PREMIUM_EVAL.md) | офлайн-оцінка Premium-функцій «Відкриття» і «Разом» |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | C4, UML, ER, масштабування |
| [QUALITY.md](docs/QUALITY.md) | тестування, навантаження, ISO/IEC 25010 |
| [MONETIZATION.md](docs/MONETIZATION.md) | бізнес-модель і юридичні умови |
| [REFERENCES.md](docs/REFERENCES.md) | джерела |
| [THESIS.md](docs/THESIS.md) | відповідність методичним рекомендаціям, науковий апарат, план записки |
| [openapi.json](docs/openapi.json) | контракт API |

## Дані та ліцензії

* MovieLens: F. M. Harper, J. A. Konstan. *The MovieLens Datasets: History and Context.* ACM TiiS, 2015. Комерційне використання потребує дозволу GroupLens.
* Дані про сервіси перегляду: JustWatch (через TMDB API). Блок «Де подивитися» потребує `TMDB_API_KEY` у `backend/.env`.
* Метадані та постери: The Movie Database (TMDB). Цей продукт використовує TMDB API, але не схвалений і не сертифікований TMDB.
