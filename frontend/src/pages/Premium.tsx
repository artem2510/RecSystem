import { useMutation, useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { Check, Gem, Infinity as InfinityIcon, Minus, SlidersHorizontal, Users } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { Plans } from "../api/types";
import { TrialButton } from "../components/Premium";
import { ErrorState, Skeleton, Spinner } from "../components/ui";
import { useAuth } from "../lib/auth";
import { hryvnia } from "../lib/format";

const FEATURES = [
  {
    icon: Users, title: "Разом",
    text: "Підбір фільму для компанії до чотирьох людей. Модель рахує прогноз для кожного й обирає те, що пасує всім, а не лише більшості.",
    link: "/together",
  },
  {
    icon: Gem, title: "Відкриття",
    text: "Маловідомі фільми, які модель вважає влучними саме для вас. Без найпопулярнішої чверті каталогу, яку ви, найімовірніше, вже бачили.",
    link: "/discover?discover=1",
  },
  {
    icon: InfinityIcon, title: "Настрій без обмежень",
    text: "Описуйте настрій своїми словами скільки завгодно разів на день і отримуйте до 50 фільмів у підбірці.",
    link: "/discover",
  },
  {
    icon: SlidersHorizontal, title: "Керування підбіркою",
    text: "Повзунок між точністю та різноманітністю: від «найвірогідніше сподобається» до «покажи щось нове».",
    link: "/discover",
  },
];

function rows(d: Plans): [string, ReactNode, ReactNode][] {
  const yes = <Check className="mx-auto h-4 w-4 text-gold-400" aria-label="так" />;
  const no = <Minus className="mx-auto h-4 w-4 text-fog-600" aria-label="ні" />;
  return [
    ["Персональна підбірка за вісьмома намірами", yes, yes],
    ["Пояснення кожної рекомендації", yes, yes],
    ["Профіль смаку та аналітика", yes, yes],
    ["«Де подивитися» на сторінці фільму", yes, yes],
    ["Бути учасником «Разом» за кодом смаку", yes, yes],
    ["Фільмів у підбірці", `до ${d.free.max_items}`, `до ${d.premium.max_items}`],
    ["Описів настрою своїми словами на день", String(d.free.mood_queries_per_day), "без обмежень"],
    [`«Разом»: підбір для ${d.group_max_members} людей`, no, yes],
    ["Режим «Відкриття»", no, yes],
    ["Керування різноманітністю", no, yes],
  ];
}

export default function PremiumPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [chosen, setChosen] = useState("premium_year");
  const plans = useQuery({ queryKey: ["plans"], queryFn: api.plans });
  const checkout = useMutation({
    mutationFn: api.checkout,
    onSuccess: (r) => navigate(r.checkout_url),
  });

  if (plans.error) return <div className="container-page py-20"><ErrorState error={plans.error} /></div>;
  const d = plans.data;
  const monthly = d?.plans.find((p) => p.code === "premium_month");
  const yearly = d?.plans.find((p) => p.code === "premium_year");
  const saving = monthly && yearly ? Math.round((1 - yearly.price / (monthly.price * 12)) * 100) : 0;

  return (
    <div className="container-page py-12">
      <div className="eyebrow">Premium</div>
      <h1 className="h-display mt-3 max-w-3xl text-4xl sm:text-5xl">Кіно для всієї компанії і фільми, про які ви ще не чули</h1>
      <p className="mt-4 max-w-2xl text-fog-400">
        Основне в «Ракурсі» безкоштовне назавжди. Premium додає те, що потрібно, коли дивитеся не самі або коли
        популярне вже переглянуто.
      </p>
      {user && !user.premium && <div className="mt-7"><TrialButton /></div>}

      <div className="mt-12 grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
        {FEATURES.map((f) => (
          <Link key={f.title} to={user ? f.link : "/register"} className="card group p-6 transition-colors hover:border-gold-500/40">
            <f.icon className="h-6 w-6 text-gold-400" strokeWidth={1.75} />
            <h2 className="h-display mt-4 text-xl group-hover:text-gold-300">{f.title}</h2>
            <p className="mt-2 text-sm leading-relaxed text-fog-400">{f.text}</p>
          </Link>
        ))}
      </div>

      {!d ? <Skeleton className="mt-12 h-96" /> : (
        <div className="mt-12 grid gap-6 lg:grid-cols-[1fr_360px]">
          <section className="card overflow-x-auto p-2 sm:p-4">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-fog-500">
                  <th className="px-3 py-3 font-normal">Можливість</th>
                  <th className="w-28 px-3 py-3 text-center font-normal">Базовий<div className="mt-0.5 text-fog-300">0 ₴</div></th>
                  <th className="w-28 px-3 py-3 text-center font-normal text-gold-300">Premium<div className="mt-0.5">від {hryvnia(Math.round((yearly?.price ?? 0) / 12))}/міс</div></th>
                </tr>
              </thead>
              <tbody>
                {rows(d).map(([label, free, paid]) => (
                  <tr key={label} className="border-t border-ink-800">
                    <td className="px-3 py-3 text-fog-300">{label}</td>
                    <td className="px-3 py-3 text-center text-fog-400">{free}</td>
                    <td className="px-3 py-3 text-center text-fog-100">{paid}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="card self-start border-gold-500/40 p-7">
            <h2 className="h-display text-2xl">Оформити Premium</h2>
            <div className="mt-4 space-y-2" role="radiogroup" aria-label="Період підписки">
              {d.plans.map((p) => (
                <button
                  key={p.code}
                  role="radio"
                  aria-checked={chosen === p.code}
                  onClick={() => setChosen(p.code)}
                  className={clsx("flex w-full items-baseline justify-between rounded-xl border px-4 py-3 text-left transition-colors",
                    chosen === p.code ? "border-gold-500/60 bg-gold-500/10" : "border-ink-700 hover:border-ink-600")}
                >
                  <span className="text-sm">
                    {p.days > 31 ? "Рік" : "Місяць"}
                    {p.code === yearly?.code && saving > 0 && <span className="ml-2 text-xs text-gold-300">−{saving}%</span>}
                  </span>
                  <span className="font-display text-xl">{hryvnia(p.price)}</span>
                </button>
              ))}
            </div>
            <div className="mt-6">
              {user?.premium ? (
                <Link to="/account" className="btn-ghost w-full">Premium уже активний</Link>
              ) : user ? (
                <button className="btn-primary w-full" disabled={!d.available || checkout.isPending} onClick={() => checkout.mutate(chosen)}>
                  {checkout.isPending && <Spinner />} Оформити Premium
                </button>
              ) : (
                <Link to="/register" className="btn-primary w-full">Почати</Link>
              )}
              {checkout.error && <p className="mt-3 text-sm text-red-300">{checkout.error.message}</p>}
              <p className="mt-3 text-xs leading-relaxed text-fog-500">
                Автопродовження можна вимкнути будь-коли, доступ збережеться до кінця сплаченого періоду.
                {d.sandbox && " Оплата працює в тестовому режимі: реальні кошти не списуються."}
              </p>
            </div>
          </section>
        </div>
      )}
      <p className="mt-8 max-w-2xl text-xs leading-relaxed text-fog-500">
        Якість рекомендацій, пояснення та право забрати чи видалити свої дані від тарифу не залежать. Рекомендації не продаються:
        жоден фільм не потрапляє в підбірку за гроші.
      </p>
    </div>
  );
}
