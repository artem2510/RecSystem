import { useMutation, useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { Check } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { Entitlements } from "../api/types";
import { ErrorState, Skeleton, Spinner } from "../components/ui";
import { useAuth } from "../lib/auth";
import { count, hryvnia } from "../lib/format";

const features = (e: Entitlements) => [
  `До ${count(e.max_items, "фільму", "фільмів", "фільмів")} у підбірці`,
  e.mood_queries_per_day === null
    ? "Опис настрою своїми словами без обмежень"
    : `${count(e.mood_queries_per_day, "опис", "описи", "описів")} настрою своїми словами на день`,
  ...(e.diversity_control ? ["Керування балансом точності та різноманітності"] : []),
];

const COMMON = ["Усі вісім намірів перегляду", "Пояснення кожної рекомендації", "Повний профіль смаку та аналітика"];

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
      <div className="eyebrow">Тарифи</div>
      <h1 className="h-display mt-3 max-w-2xl text-4xl sm:text-5xl">Основне — безкоштовно. Premium — для тих, хто дивиться багато</h1>

      {!d ? <Skeleton className="mt-10 h-96" /> : (
        <div className="mt-10 grid max-w-4xl gap-6 md:grid-cols-2">
          <section className="card p-7">
            <h2 className="h-display text-2xl">Базовий</h2>
            <div className="mt-3 font-display text-4xl">0 ₴</div>
            <FeatureList items={[...COMMON, ...features(d.free)]} />
            {!user && <Link to="/register" className="btn-ghost mt-8 w-full">Створити акаунт</Link>}
          </section>

          <section className="card border-gold-500/40 p-7">
            <h2 className="h-display text-2xl">Premium</h2>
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
            <FeatureList items={[...COMMON, ...features(d.premium)]} />
            <div className="mt-8">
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
              {d.sandbox && <p className="mt-3 text-xs text-fog-500">Оплата працює в тестовому режимі: реальні кошти не списуються.</p>}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

function FeatureList({ items }: { items: string[] }) {
  return (
    <ul className="mt-6 space-y-3 text-sm text-fog-300">
      {items.map((t) => (
        <li key={t} className="flex gap-3"><Check className="mt-0.5 h-4 w-4 shrink-0 text-gold-400" />{t}</li>
      ))}
    </ul>
  );
}
