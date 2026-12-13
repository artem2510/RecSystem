import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import { EmptyState, ErrorState, Skeleton, Spinner } from "../components/ui";
import { useAuth } from "../lib/auth";
import { hryvnia } from "../lib/format";

/** Сторінка тестової оплати: імітує форму провайдера, карткові дані не запитуються. */
export default function CheckoutPage() {
  const { id = "" } = useParams();
  const { refresh } = useAuth();
  const qc = useQueryClient();
  const payment = useQuery({ queryKey: ["payment", id], queryFn: () => api.payment(id) });
  const confirm = useMutation({
    mutationFn: () => api.confirmSandboxPayment(id),
    onSuccess: async (p) => {
      qc.setQueryData(["payment", id], p);
      qc.invalidateQueries({ queryKey: ["subscription"] });
      qc.invalidateQueries({ queryKey: ["recs"] });
      await refresh();
    },
  });
  const p = payment.data;

  return (
    <div className="container-page flex justify-center py-16">
      <div className="w-full max-w-md">
        {payment.error && <ErrorState error={payment.error} />}
        {payment.isLoading && <Skeleton className="h-72" />}
        {p?.status === "paid" && (
          <EmptyState
            title="Premium активовано"
            text="Довші підбірки, необмежені описи настрою та керування різноманітністю вже доступні."
            action={<Link to="/discover" className="btn-primary">До підбірки</Link>}
          />
        )}
        {p && p.status !== "paid" && (
          <div className="card p-7">
            <div className="eyebrow">Оформлення підписки</div>
            <h1 className="h-display mt-2 text-3xl">{p.plan_name}</h1>
            <dl className="mt-6 flex items-baseline justify-between border-t border-ink-700 pt-5">
              <dt className="text-sm text-fog-400">До сплати</dt>
              <dd className="font-display text-3xl">{hryvnia(p.amount)}</dd>
            </dl>
            <p className="mt-5 rounded-xl border border-gold-500/30 bg-gold-500/10 px-4 py-3 text-sm leading-relaxed text-gold-300">
              Тестовий режим. Реальна оплата не виконується, дані картки не потрібні: кнопка нижче імітує успішну відповідь платіжного сервісу.
            </p>
            <button className="btn-primary mt-6 w-full" disabled={confirm.isPending || p.status === "failed"} onClick={() => confirm.mutate()}>
              {confirm.isPending && <Spinner />} Підтвердити тестову оплату
            </button>
            {confirm.error && <p className="mt-3 text-sm text-red-300">{confirm.error.message}</p>}
            <Link to="/premium" className="btn-quiet mt-2 w-full">Повернутися до тарифів</Link>
          </div>
        )}
      </div>
    </div>
  );
}
