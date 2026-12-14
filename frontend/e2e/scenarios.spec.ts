import { expect, type Page, test } from "@playwright/test";

const PASSWORD = "zelenyi-kit-na-dakhu";

async function register(page: Page) {
  const email = `e2e-${Date.now()}-${Math.floor(Math.random() * 1e6)}@example.com`;
  await page.goto("/register");
  await page.getByLabel("Ім'я").fill("Наскрізний тест");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/Пароль/).fill(PASSWORD);
  await page.getByRole("button", { name: "Продовжити" }).click();
  await expect(page).toHaveURL(/onboarding/);
  return email;
}

async function login(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Пароль").fill(password);
  await page.getByRole("button", { name: "Увійти" }).click();
  await expect(page).not.toHaveURL(/login/); // після входу — підбірка або сторінка, з якої перенаправило
}

/** Завершує онбординг через API, щоб сценарій перевіряв лише свою частину. */
async function skipOnboarding(page: Page) {
  await page.evaluate(() =>
    fetch("/api/v1/me/onboarding/complete", { method: "POST", headers: { Authorization: `Bearer ${localStorage.getItem("rakurs.token")}` } }));
}

test("гість бачить каталог, але не персональну підбірку", async ({ page }) => {
  await page.goto("/catalog");
  await expect(page.locator('a[href^="/movie/"]').first()).toBeVisible();
  await page.goto("/discover");
  await expect(page).toHaveURL(/login/);
});

test("намір змінює підбірку, а рекомендація має пояснення", async ({ page }) => {
  await login(page, "demo@rakurs.app", "kino-vechir-2026");
  await expect(page.getByRole("heading", { name: "Ваша персональна підбірка" })).toBeVisible();
  await page.getByRole("button", { name: "Романтичний вечір" }).click();
  await expect(page.getByRole("heading", { name: /Для настрою «Романтичний вечір»/ })).toBeVisible();
  await page.getByPlaceholder(/Опишіть настрій/).fill("хочу поплакати");
  await page.getByRole("button", { name: /Підібрати/ }).click();
  await expect(page.getByRole("heading", { name: /Емоційне розвантаження/ })).toBeVisible();
  await expect(page.locator('a[href^="/movie/"]').first()).toBeVisible();
});

test("Premium: тестова оплата відкриває платні можливості, підписку можна скасувати", async ({ page }) => {
  await register(page);
  await skipOnboarding(page);
  await page.goto("/discover");
  await expect(page.getByLabel("Різноманітність")).toBeDisabled();

  await page.goto("/premium");
  await page.getByRole("radio", { name: /Місяць/ }).click();
  await page.getByRole("button", { name: "Оформити Premium" }).click();
  await expect(page.getByText("Тестовий режим.")).toBeVisible();
  await page.getByRole("button", { name: "Підтвердити тестову оплату" }).click();
  await expect(page.getByText("Premium активовано")).toBeVisible();

  await page.getByRole("link", { name: "До підбірки" }).click();
  await expect(page.getByLabel("Різноманітність")).toBeEnabled();
  await page.goto("/account");
  await page.getByRole("button", { name: "Вимкнути автопродовження" }).click();
  await expect(page.getByText(/Доступ діє до/)).toBeVisible();
});

test("видалення акаунта потребує пароля", async ({ page }) => {
  const email = await register(page);
  await skipOnboarding(page);
  await page.goto("/account");
  await page.getByRole("button", { name: "Видалити акаунт" }).click();
  await page.getByLabel(/Підтвердьте паролем/).fill("wrong-password");
  await page.getByRole("button", { name: "Видалити назавжди" }).click();
  await expect(page.getByText("Невірний пароль")).toBeVisible();
  await page.getByLabel(/Підтвердьте паролем/).fill(PASSWORD);
  await page.getByRole("button", { name: "Видалити назавжди" }).click();
  await expect(page.getByRole("link", { name: "Увійти" })).toBeVisible();
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Пароль").fill(PASSWORD);
  await page.getByRole("button", { name: "Увійти" }).click();
  await expect(page.getByText("Невірний email або пароль")).toBeVisible();
});

test("адміністратор знімає фільм з публікації, звичайний користувач не має доступу", async ({ page }) => {
  await login(page, "demo@rakurs.app", "kino-vechir-2026");
  await page.goto("/admin");
  await expect(page.getByText("Недостатньо прав")).toBeVisible();
  await page.getByTitle("Вийти").click();

  await login(page, "admin-e2e@rakurs.app", "admin-e2e-password");
  await page.goto("/admin");
  await expect(page.getByText("MRR")).toBeVisible();
  await page.getByRole("tab", { name: "Каталог" }).click();
  await page.getByPlaceholder("Пошук за назвою").fill("Toy Story 2");
  const row = page.getByRole("row", { name: /Toy Story 2/ });
  await row.getByRole("button", { name: "Зняти з публікації" }).click();
  await expect(row.getByRole("button", { name: "Опублікувати" })).toBeVisible();
  await page.getByRole("tab", { name: "Журнал дій" }).click();
  await expect(page.getByText("Змінено фільм").first()).toBeVisible();
});

test("сторінка дослідження показує результати експериментів", async ({ page }) => {
  await page.goto("/lab");
  for (const title of ["Порівняння методів на «теплих» користувачах", "Холодний старт: якість залежно від кількості оцінок", "Чи справді настрій змінює підбірку"])
    await expect(page.getByRole("heading", { name: title })).toBeVisible();
});

test("сторінка фільму показує, де його подивитися, і запам'ятовує країну", async ({ page }) => {
  // Відповідь TMDB підставлено: сценарій не залежить від мережі й ключа API
  const offers = {
    UA: { status: "ok", region: "UA", regions: ["PL", "UA"], link: "https://www.themoviedb.org/movie/603/watch?locale=UA",
      groups: [{ type: "flatrate", label: "Підписка", providers: [{ id: 539, name: "Megogo", logo_path: null }] }] },
    PL: { status: "none", region: "PL", regions: ["PL", "UA"], link: null, groups: [] },
  };
  await page.route(/\/api\/v1\/movies\/\d+\/watch/, (route) => {
    const region = new URL(route.request().url()).searchParams.get("region") as "UA" | "PL";
    return route.fulfill({ json: offers[region] });
  });
  await page.goto("/catalog");
  await page.locator('a[href^="/movie/"]').first().click();
  const block = page.locator("section", { has: page.getByText("Де подивитися") });
  const megogo = block.getByRole("link", { name: "Megogo" });
  await expect(megogo).toHaveAttribute("href", offers.UA.link);
  await expect(block.getByText("Дані про доступність: JustWatch")).toBeVisible();
  await block.getByLabel("Країна").selectOption("PL");
  await expect(block.getByText(/не пропонує жоден легальний онлайн-сервіс/)).toBeVisible();
  await page.reload();
  await expect(block.getByLabel("Країна")).toHaveValue("PL");
});

test("«Разом»: пробний Premium і спільний підбір за кодом смаку друга", async ({ page }) => {
  const login = await page.request.post("/api/v1/auth/login", { data: { email: "demo@rakurs.app", password: "kino-vechir-2026" } });
  const token = (await login.json()).access_token;
  const friend = await page.request.post("/api/v1/me/taste-code", { headers: { Authorization: `Bearer ${token}` } });
  const code: string = (await friend.json()).code;

  await register(page);
  await skipOnboarding(page);
  await page.goto("/together");
  await expect(page.getByRole("heading", { name: /у Premium/ })).toBeVisible();
  await page.getByRole("button", { name: /Спробувати 7 днів/ }).first().click();

  await page.getByLabel("Код смаку друга").fill(code.toLowerCase());
  await page.getByRole("button", { name: "Додати" }).click();
  await expect(page.getByRole("button", { name: /^Прибрати / })).toBeVisible();
  await page.getByRole("button", { name: "Розслабитися" }).click();
  await page.getByRole("button", { name: "Підібрати для всіх" }).click();
  await expect(page.getByRole("heading", { name: "Для 2 глядачів" })).toBeVisible();
  await expect(page.locator('a[href^="/movie/"]').first()).toContainText("Ви");

  await page.goto("/discover?discover=1");
  await expect(page.getByRole("heading", { name: "Відкриття" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Режим «Відкриття»/ })).toHaveAttribute("aria-pressed", "true");
});
