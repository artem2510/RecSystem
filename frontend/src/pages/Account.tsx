import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { TasteCodeCard, TrialButton } from "../components/Premium";
import { ErrorState, Skeleton } from "../components/ui";
import { useAuth } from "../lib/auth";
import { date, hryvnia } from "../lib/format";

const STATUS = { pending: "очікує оплати", paid: "сплачено", failed: "відхилено" } as const;

export default function AccountPage() {
  const { user } = useAuth();
  const sub = useQuery({ queryKey: ["subscription"], queryFn: api.subscription });

  return (
    <div className="container-page max-w-3xl py-12">
      <div className="eyebrow">Акаунт</div>
      <h1 className="h-display mt-3 text-4xl">{user?.display_name}</h1>
      <p className="mt-2 text-sm text-fog-400">{user?.email}</p>
      {sub.error && <div className="mt-10"><ErrorState error={sub.error} /></div>}
      {sub.isLoading && <Skeleton className="mt-10 h-48" />}
      {sub.data && <SubscriptionCard />}
      <div className="mt-6"><TasteCodeCard /></div>
      <PersonalData />
    </div>
  );
}

function SubscriptionCard() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["subscription"], queryFn: api.subscription });
  const cancel = useMutation({
    mutationFn: api.cancelSubscription,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["subscription"] }),
  });
  if (!data) return null;
  const { subscription: s, entitlements: e, payments } = data;
  return (
    <section className="card mt-10 p-7">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="eyebrow">Тариф</div>
          <h2 className="h-display mt-2 text-2xl">{e.premium ? s?.plan_name ?? "Premium" : "Базовий"}</h2>
          {s && (
            <p className="mt-2 text-sm text-fog-400">
              {s.trial ? "Пробний період діє до" : s.auto_renew ? "Наступне продовження" : "Доступ діє до"} {date(s.current_period_end)}
            </p>
          )}
          {!e.premium && e.mood_queries_per_day !== null && (
            <p className="mt-2 text-sm text-fog-400">Описів настрою сьогодні: {data.mood_queries_used} з {e.mood_queries_per_day}</p>
          )}
        </div>
        {!e.premium && <TrialButton label="Перейти на Premium" />}
        {s?.trial && <Link to="/premium" className="btn-primary">Оформити Premium</Link>}
        {s?.auto_renew && (
          <button className="btn-ghost" disabled={cancel.isPending} onClick={() => cancel.mutate()}>Вимкнути автопродовження</button>
        )}
      </div>
      {payments.length > 0 && (
        <table className="mt-6 w-full text-sm">
          <thead>
            <tr className="border-b border-ink-700 text-left text-xs text-fog-500">
              <th className="py-2 font-normal">Дата</th><th className="font-normal">Тариф</th>
              <th className="font-normal">Стан</th><th className="text-right font-normal">Сума</th>
            </tr>
          </thead>
          <tbody>
            {payments.map((p) => (
              <tr key={p.id} className="border-b border-ink-800 last:border-0">
                <td className="py-2.5 text-fog-400">{date(p.created_at)}</td>
                <td>{p.plan_name}</td>
                <td className="text-fog-400">{STATUS[p.status]}{p.sandbox && " (тест)"}</td>
                <td className="text-right tabular-nums">{hryvnia(p.amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function PersonalData() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [open, setOpen] = useState(false);
  const exportData = useMutation({
    mutationFn: api.exportData,
    onSuccess: (data) => {
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      const a = Object.assign(document.createElement("a"), { href: url, download: "rakurs-my-data.json" });
      a.click();
      URL.revokeObjectURL(url);
    },
  });
  const remove = useMutation({
    mutationFn: () => api.deleteAccount(password),
    onSuccess: () => { logout(); navigate("/"); },
  });
  const submit = (e: FormEvent) => { e.preventDefault(); remove.mutate(); };

  return (
    <section className="card mt-6 p-7">
      <div className="eyebrow">Персональні дані</div>
      <p className="mt-3 max-w-xl text-sm leading-relaxed text-fog-400">
        Система зберігає ваші оцінки, списки, описи настрою та історію взаємодій, щоб будувати рекомендації. Ви можете забрати ці дані або видалити їх разом з акаунтом.
      </p>
      <div className="mt-5 flex flex-wrap gap-3">
        <button className="btn-ghost" disabled={exportData.isPending} onClick={() => exportData.mutate()}>Завантажити мої дані</button>
        {user?.role !== "admin" && <button className="btn-quiet" onClick={() => setOpen((o) => !o)}>Видалити акаунт</button>}
      </div>
      {open && (
        <form onSubmit={submit} className="mt-5 max-w-sm space-y-3 border-t border-ink-700 pt-5">
          <label className="block text-sm text-fog-300">
            Усі дані буде видалено назавжди. Підтвердьте паролем:
            <input type="password" required autoComplete="current-password" className="input mt-2" value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          {remove.error && <p className="text-sm text-red-300">{remove.error.message}</p>}
          <button className="btn border border-red-500/40 text-red-300 hover:bg-red-500/10" disabled={remove.isPending}>Видалити назавжди</button>
        </form>
      )}
    </section>
  );
}
