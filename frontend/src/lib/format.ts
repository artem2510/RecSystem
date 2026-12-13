import type { Factor } from "../api/types";
import { C } from "./palette";

const TMDB = "https://image.tmdb.org/t/p";

export const poster = (path: string | null, size: "w185" | "w342" | "w500" | "w780" = "w342") =>
  path ? `${TMDB}/${size}${path}` : null;

export const backdrop = (path: string | null, size: "w780" | "w1280" | "original" = "w1280") =>
  path ? `${TMDB}/${size}${path}` : null;

export const providerLogo = (path: string) => `${TMDB}/w92${path}`;

export const runtime = (min: number | null) => {
  if (!min) return null;
  const h = Math.floor(min / 60);
  return h ? `${h} год ${min % 60} хв` : `${min} хв`;
};

export const hryvnia = (x: number) => `${x.toLocaleString("uk", { maximumFractionDigits: 2 })} ₴`;

/** Сервер віддає час у UTC без позначки поясу. */
const parseUtc = (iso: string) => new Date(/Z|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
export const date = (iso: string) => parseUtc(iso).toLocaleDateString("uk", { day: "numeric", month: "short", year: "numeric" });
export const dateTime = (iso: string) => parseUtc(iso).toLocaleString("uk", { dateStyle: "medium", timeStyle: "short" });

export const pct = (x: number, digits = 0) => `${(x * 100).toFixed(digits)}%`;

export function plural(n: number, one: string, few: string, many: string) {
  const m10 = n % 10;
  const m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return one;
  if (m10 >= 2 && m10 <= 4 && (m100 < 10 || m100 >= 20)) return few;
  return many;
}

export const FACTORS: Record<Factor, { label: string; short: string; color: string; description: string }> = {
  collaborative: {
    label: "Колаборативна фільтрація",
    short: "Схожі глядачі",
    color: C.gold400,
    description: "iALS: що дивляться та високо оцінюють люди зі схожими смаками",
  },
  content: {
    label: "Контентна схожість",
    short: "Зміст і жанри",
    color: C.blue,
    description: "Sentence-BERT: близькість сюжету до фільмів, які вам сподобались, і жанрові вподобання",
  },
  emotion: {
    label: "Емоційний контекст",
    short: "Настрій",
    color: C.rose,
    description: "Відповідність емоційного профілю фільму обраному наміру перегляду",
  },
  quality: {
    label: "Пріор якості",
    short: "Якість",
    color: C.slate,
    description: "Байєсівська середня оцінка та популярність — домінує, поки про вас мало даних",
  },
};

export const FACTOR_ORDER: Factor[] = ["collaborative", "content", "emotion", "quality"];

export const WEIGHT_TO_FACTOR = { alpha: "content", beta: "collaborative", gamma: "emotion", delta: "quality" } as const;

export const DAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"];

/** Число з узгодженим іменником: count(3, "фільм", "фільми", "фільмів") → "3 фільми". */
export const count = (n: number, one: string, few: string, many: string) => `${n} ${plural(n, one, few, many)}`;
