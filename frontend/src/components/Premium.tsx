import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Crown, RefreshCw } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../lib/auth";
import { Spinner } from "./ui";

/** Кнопка пробного періоду; для тих, хто його вже використав, — перехід до тарифів. */
export function TrialButton({ className = "btn-primary", label }: { className?: string; label?: string }) {
  const { user, refresh } = useAuth();
  const qc = useQueryClient();
  const sub = useQuery({ queryKey: ["subscription"], queryFn: api.subscription, enabled: Boolean(user) });
  const trial = useMutation({
    mutationFn: api.startTrial,
    onSuccess: async () => {
      qc.invalidateQueries({ queryKey: ["subscription"] });
      qc.invalidateQueries({ queryKey: ["recs"] });
      await refresh();
    },
  });
  if (!user) return <Link to="/register" className={className}>Створити акаунт</Link>;
  if (!sub.data?.trial_available) return <Link to="/premium" className={className}>{label ?? "Оформити Premium"}</Link>;
  return (
    <div>
      <button className={className} disabled={trial.isPending} onClick={() => trial.mutate()}>
        {trial.isPending ? <Spinner /> : <Crown className="h-4 w-4" />} Спробувати 7 днів безкоштовно
      </button>
      {trial.error && <p className="mt-2 text-sm text-red-300">{trial.error.message}</p>}
    </div>
  );
}

export function PremiumBadge() {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-gold-500/40 bg-gold-500/10 px-2 py-0.5 text-[11px] font-medium text-gold-300">
      <Crown className="h-3 w-3" /> Premium
    </span>
  );
}

/** «Код смаку»: користувач сам вирішує, чи можуть друзі підбирати фільми з урахуванням його смаку. */
export function TasteCodeCard() {
  const qc = useQueryClient();
  const [copied, setCopied] = useState(false);
  const code = useQuery({ queryKey: ["taste-code"], queryFn: api.tasteCode });
  const update = (data: { code: string | null }) => qc.setQueryData(["taste-code"], data);
  const create = useMutation({ mutationFn: api.newTasteCode, onSuccess: update });
  const remove = useMutation({ mutationFn: api.deleteTasteCode, onSuccess: () => update({ code: null }) });
  const value = code.data?.code;
  const copy = async () => {
    if (!value) return;
    await navigator.clipboard?.writeText(value).catch(() => undefined);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <section className="card p-6">
      <div className="eyebrow">Мій код смаку</div>
      {value ? (
        <>
          <div className="mt-3 flex items-center gap-3">
            <span data-testid="taste-code" className="font-display text-3xl tracking-[0.15em] text-gold-300">{value}</span>
            <button className="btn-quiet px-2" onClick={copy} title="Скопіювати" aria-label="Скопіювати код">
              <Copy className="h-4 w-4" />
            </button>
            {copied && <span className="text-xs text-fog-400">Скопійовано</span>}
          </div>
          <p className="mt-3 text-sm leading-relaxed text-fog-400">
            Надішліть код другові, і він зможе підібрати фільм для вас обох. Ваші оцінки він не побачить:
            лише ім'я та те, наскільки фільм пасує кожному.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <button className="btn-ghost text-xs" disabled={create.isPending} onClick={() => create.mutate()}>
              <RefreshCw className="h-3.5 w-3.5" /> Новий код
            </button>
            <button className="btn-quiet text-xs" disabled={remove.isPending} onClick={() => remove.mutate()}>Вимкнути</button>
          </div>
        </>
      ) : (
        <>
          <p className="mt-3 text-sm leading-relaxed text-fog-400">
            Створіть код, щоб друзі могли запросити вас у спільний підбір. Код можна будь-коли змінити або вимкнути.
            Бути учасником можна й на безкоштовному тарифі.
          </p>
          <button className="btn-ghost mt-4" disabled={create.isPending || code.isLoading} onClick={() => create.mutate()}>
            Створити код
          </button>
        </>
      )}
    </section>
  );
}
