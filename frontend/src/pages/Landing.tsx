import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Gem, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { Poster } from "../components/Poster";
import { ContextIcon } from "../components/ui";
import { useAuth } from "../lib/auth";
import { FACTOR_ORDER, FACTORS } from "../lib/format";

const STEPS = [
  {
    n: "01",
    title: "Розкажіть, який у вас настрій",
    text: "Оберіть намір або опишіть його своїми словами. Мовна модель визначить емоційний контекст навіть із фрази «втомився після роботи, хочу чогось легкого».",
  },
  {
    n: "02",
    title: "Система поєднує чотири сигнали",
    text: "Ваші оцінки, смаки схожих глядачів, зміст і настрій фільмів. Ваги складових адаптуються: що більше ви оцінюєте, то більше персоналізація.",
  },
  {
    n: "03",
    title: "Кожна рекомендація пояснена",
    text: "Видно, чому фільм потрапив у добірку: на який улюблений фільм він схожий, який прогноз вашої оцінки і які емоції в ньому переважають.",
  },
];

export default function LandingPage() {
  const { user } = useAuth();
  const movies = useQuery({ queryKey: ["landing-wall"], queryFn: () => api.movies({ sort: "popular", size: 28 }) });
  const tax = useQuery({ queryKey: ["taxonomy"], queryFn: api.taxonomy });
  const wall = movies.data?.items ?? [];
  const cta = user ? "/discover" : "/register";

  return (
    <div>
      <section className="relative overflow-hidden border-b border-ink-800">
        <div className="pointer-events-none absolute inset-0 opacity-[0.22]" aria-hidden>
          <div className="grid -rotate-6 scale-110 grid-cols-7 gap-3 pt-6">
            {wall.map((m) => (
              <Poster key={m.id} path={m.poster_path} title="" size="w185" />
            ))}
          </div>
        </div>
        <div className="absolute inset-0 bg-gradient-to-b from-ink-950/70 via-ink-950/90 to-ink-950" aria-hidden />
        <div className="container-page relative py-24 sm:py-36">
          <div className="max-w-3xl animate-fade-up">
            <div className="eyebrow text-gold-400/90">Рекомендаційна система з емоційним контекстом</div>
            <h1 className="h-display mt-5 text-5xl leading-[1.04] sm:text-7xl">
              Кіно, яке пасує <em className="font-normal text-gold-300">вашому настрою</em>
            </h1>
            <p className="mt-6 max-w-xl text-base leading-relaxed text-fog-300 sm:text-lg">
              Ракурс вивчає ваш смак, розуміє, чого вам хочеться саме зараз, і чесно пояснює кожну пораду.
            </p>
            <div className="mt-10 flex flex-wrap gap-3">
              <Link to={cta} className="btn-primary px-6 py-3 text-[15px]">
                {user ? "До моєї підбірки" : "Отримати підбірку"} <ArrowRight className="h-4 w-4" />
              </Link>
              <Link to="/lab" className="btn-ghost px-6 py-3 text-[15px]">Як це працює</Link>
            </div>
          </div>
        </div>
      </section>

      <section className="container-page py-20">
        <div className="eyebrow">Вісім намірів перегляду</div>
        <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {(tax.data?.contexts ?? []).map((c) => (
            <Link key={c.code} to={user ? `/discover?context=${c.code}` : "/register"} className="card group p-5 transition-colors hover:border-ink-600">
              <ContextIcon code={c.code} className="h-5 w-5 text-gold-400" />
              <div className="mt-4 font-medium">{c.name}</div>
              <div className="mt-1 text-xs leading-relaxed text-fog-500">{c.description}</div>
            </Link>
          ))}
        </div>
      </section>

      <section className="border-y border-ink-800 bg-ink-900/40">
        <div className="container-page grid gap-12 py-20 lg:grid-cols-3">
          {STEPS.map((s) => (
            <div key={s.n}>
              <div className="font-display text-sm text-gold-400">{s.n}</div>
              <h3 className="h-display mt-3 text-2xl">{s.title}</h3>
              <p className="mt-3 text-sm leading-relaxed text-fog-400">{s.text}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="container-page py-20">
        <div className="grid items-center gap-12 lg:grid-cols-2">
          <div>
            <div className="eyebrow">Гібридна модель</div>
            <h2 className="h-display mt-3 text-4xl leading-tight">Чотири джерела сигналу та ваги, що адаптуються</h2>
            <p className="mt-4 text-fog-400">
              Для нового користувача система спирається на якість і популярність фільмів. З кожною оцінкою
              зростає довіра до колаборативної моделі.
              Ваги відкалібровано на даних MovieLens. Результати експериментів відкрито опубліковано в розділі «Дослідження».
            </p>
            <Link to="/lab" className="btn-ghost mt-8">Результати експериментів <ArrowRight className="h-4 w-4" /></Link>
          </div>
          <div className="space-y-3">
            {FACTOR_ORDER.map((f) => (
              <div key={f} className="card flex items-start gap-4 p-5">
                <span className="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: FACTORS[f].color }} />
                <div>
                  <div className="font-medium">{FACTORS[f].label}</div>
                  <div className="mt-1 text-sm text-fog-400">{FACTORS[f].description}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="border-t border-ink-800 bg-ink-900/40">
        <div className="container-page grid items-center gap-10 py-20 lg:grid-cols-[1fr_1.2fr]">
          <div>
            <div className="eyebrow">Premium</div>
            <h2 className="h-display mt-3 text-4xl leading-tight">Коли дивитеся не самі</h2>
            <p className="mt-4 text-fog-400">
              Основне безкоштовне. Premium додає спільний підбір для компанії та пошук маловідомих фільмів під ваш смак.
              Перші сім днів можна спробувати безкоштовно.
            </p>
            <Link to={user ? "/premium" : "/register"} className="btn-primary mt-8">Що дає Premium <ArrowRight className="h-4 w-4" /></Link>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="card p-6">
              <Users className="h-6 w-6 text-gold-400" strokeWidth={1.75} />
              <div className="mt-4 font-medium">Разом</div>
              <p className="mt-2 text-sm leading-relaxed text-fog-400">
                Додайте коди смаку друзів, і система обере фільм, який пасує кожному, а не лише більшості.
              </p>
            </div>
            <div className="card p-6">
              <Gem className="h-6 w-6 text-gold-400" strokeWidth={1.75} />
              <div className="mt-4 font-medium">Відкриття</div>
              <p className="mt-2 text-sm leading-relaxed text-fog-400">
                Сильні, але маловідомі фільми, які модель вважає влучними саме для вас.
              </p>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
