import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { type ReactNode, useState } from "react";
import { api } from "../api/client";
import { EmptyState, ErrorState, Skeleton, Spinner, Stat } from "../components/ui";
import { useDebounced } from "../hooks/useDebounced";
import { useAuth } from "../lib/auth";
import { count, date, dateTime, hryvnia, pct } from "../lib/format";

const TABS = [
  { k: "overview", l: "Огляд" },
  { k: "users", l: "Користувачі" },
  { k: "movies", l: "Каталог" },
  { k: "audit", l: "Журнал дій" },
] as const;
type Tab = (typeof TABS)[number]["k"];

export default function AdminPage() {
  const [tab, setTab] = useState<Tab>("overview");
  return (
    <div className="container-page py-12">
      <div className="eyebrow">Адміністрування</div>
      <h1 className="h-display mt-3 text-4xl">Панель керування</h1>
      <div className="mt-8 flex gap-1 overflow-x-auto border-b border-ink-800" role="tablist">
        {TABS.map((t) => (
          <button key={t.k} role="tab" aria-selected={tab === t.k} onClick={() => setTab(t.k)}
            className={clsx("-mb-px whitespace-nowrap border-b-2 px-4 py-3 text-sm transition-colors", tab === t.k ? "border-gold-400 text-fog-100" : "border-transparent text-fog-500 hover:text-fog-300")}>
            {t.l}
          </button>
        ))}
      </div>
      <div className="mt-8">
        {tab === "overview" && <Overview />}
        {tab === "users" && <Users />}
        {tab === "movies" && <Movies />}
        {tab === "audit" && <Audit />}
      </div>
    </div>
  );
}

function Overview() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", "overview"], queryFn: api.admin.overview });
  const retrain = useMutation({
    mutationFn: api.admin.retrain,
    onSuccess: () => setTimeout(() => qc.invalidateQueries({ queryKey: ["admin"] }), 4000),
  });
  if (q.error) return <ErrorState error={q.error} />;
  if (!q.data) return <Skeleton className="h-64" />;
  const { users, revenue, catalog, model, latency_7d: latency } = q.data;
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Користувачів" value={users.total} hint={`${users.new_7d} нових за 7 днів · ${users.blocked} заблоковано`} />
        <Stat label="Активні за 7 днів" value={users.active_7d} />
        <Stat label="Фільмів" value={catalog.total.toLocaleString("uk")} hint={`${catalog.unpublished} знято з публікації`} />
        <Stat label="Час відповіді p95" value={`${Math.round(latency.p95)} мс`} hint={`медіана ${Math.round(latency.p50)} мс за 7 днів`} />
      </div>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-6">
        <Stat label="MRR" value={hryvnia(revenue.mrr)} hint="регулярний місячний дохід" />
        <Stat label="Підписок" value={revenue.active_subscriptions} hint={`конверсія ${pct(revenue.conversion, 1)} · пробних ${revenue.active_trials}`} />
        <Stat label="Виручка за 30 днів" value={hryvnia(revenue.revenue_30d)} />
        <Stat label="Виручка всього" value={hryvnia(revenue.revenue_total)} />
        <Stat label="Переходи до сервісів" value={q.data.watch_clicks_30d} hint="«Де подивитися» за 30 днів" />
        <Stat label="Вечорів «Разом»" value={q.data.group_sessions_30d} hint="спільні підбори за 30 днів" />
      </div>
      {revenue.sandbox && <p className="text-xs text-fog-500">Фінансові показники сформовано тестовими платежами: реальні кошти не надходили.</p>}
      <div className="card flex flex-wrap items-center justify-between gap-4 p-6">
        <div className="text-sm text-fog-400">
          <div className="text-fog-100">Модель навчено {dateTime(model.trained_at)}</div>
          {count(model.ratings, "оцінка", "оцінки", "оцінок")}, {model.train_seconds.toFixed(1)} с · Sentence-BERT {model.sbert ? "увімкнено" : "не завантажено"}
        </div>
        <button className="btn-ghost" disabled={retrain.isPending} onClick={() => retrain.mutate()}>
          {retrain.isSuccess ? "Перенавчання запущено" : "Перенавчити модель"}
        </button>
      </div>
    </div>
  );
}

function Users() {
  const { user: me } = useAuth();
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const search = useDebounced(q, 300);
  const list = useQuery({ queryKey: ["admin", "users", search, page], queryFn: () => api.admin.users({ q: search, page }), placeholderData: keepPreviousData });
  const update = useMutation({
    mutationFn: ({ id, ...patch }: { id: number; role?: "user" | "admin"; is_active?: boolean }) => api.admin.updateUser(id, patch),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
  return (
    <TableShell query={q} onQuery={(v) => { setQ(v); setPage(1); }} placeholder="Пошук за іменем або email" list={list} page={page} onPage={setPage} error={update.error}
      head={["Користувач", "Реєстрація", "Оцінок", "Тариф", "Роль", ""]}>
      {list.data?.items.map((u) => (
        <tr key={u.id} className="border-b border-ink-800 last:border-0">
          <td className="px-5 py-3"><div className={u.is_active ? "" : "text-fog-500 line-through"}>{u.display_name}</div><div className="text-xs text-fog-500">{u.email}</div></td>
          <td className="px-3 text-fog-400">{date(u.created_at)}</td>
          <td className="px-3 tabular-nums">{u.ratings}</td>
          <td className="px-3">{u.premium ? <span className="text-gold-300">Premium</span> : "Базовий"}</td>
          <td className="px-3">
            <select aria-label={`Роль: ${u.email}`} value={u.role} disabled={u.id === me?.id || update.isPending} className="rounded-lg border border-ink-700 bg-ink-900 px-2 py-1.5 text-sm disabled:opacity-50"
              onChange={(e) => update.mutate({ id: u.id, role: e.target.value as "user" | "admin" })}>
              <option value="user">користувач</option>
              <option value="admin">адміністратор</option>
            </select>
          </td>
          <td className="px-5 text-right">
            {u.id !== me?.id && (
              <button className="btn-quiet" disabled={update.isPending} onClick={() => update.mutate({ id: u.id, is_active: !u.is_active })}>
                {u.is_active ? "Заблокувати" : "Розблокувати"}
              </button>
            )}
          </td>
        </tr>
      ))}
    </TableShell>
  );
}

function Movies() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [onlyHidden, setOnlyHidden] = useState(false);
  const [editing, setEditing] = useState<{ id: number; title: string } | null>(null);
  const search = useDebounced(q, 300);
  const list = useQuery({
    queryKey: ["admin", "movies", search, page, onlyHidden],
    queryFn: () => api.admin.movies({ q: search, page, only_unpublished: onlyHidden }),
    placeholderData: keepPreviousData,
  });
  const update = useMutation({
    mutationFn: ({ id, ...patch }: { id: number; title?: string; is_published?: boolean }) => api.admin.updateMovie(id, patch),
    onSuccess: () => { setEditing(null); qc.invalidateQueries(); },
  });
  return (
    <TableShell query={q} onQuery={(v) => { setQ(v); setPage(1); }} placeholder="Пошук за назвою" list={list} page={page} onPage={setPage} error={update.error}
      head={["Фільм", "Рік", "Стан", ""]}
      extra={<label className="flex items-center gap-2 text-sm text-fog-400"><input type="checkbox" className="accent-gold-400" checked={onlyHidden} onChange={(e) => { setOnlyHidden(e.target.checked); setPage(1); }} />лише зняті з публікації</label>}>
      {list.data?.items.map((m) => (
        <tr key={m.id} className="border-b border-ink-800 last:border-0">
          <td className="px-5 py-3">
            {editing?.id === m.id ? (
              <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); update.mutate(editing); }}>
                <input className="input py-1.5" aria-label="Назва фільму" autoFocus required maxLength={300} value={editing.title} onChange={(e) => setEditing({ id: m.id, title: e.target.value })} />
                <button className="btn-ghost py-1.5">Зберегти</button>
              </form>
            ) : (
              <button className="text-left hover:text-gold-300" title="Змінити назву" onClick={() => setEditing({ id: m.id, title: m.title })}>
                {m.title}<div className="text-xs text-fog-500">{m.title_en}</div>
              </button>
            )}
          </td>
          <td className="px-3 tabular-nums text-fog-400">{m.year}</td>
          <td className="px-3">{m.is_published ? "опубліковано" : <span className="text-gold-300">знято</span>}</td>
          <td className="px-5 text-right">
            <button className="btn-quiet" disabled={update.isPending} onClick={() => update.mutate({ id: m.id, is_published: !m.is_published })}>
              {m.is_published ? "Зняти з публікації" : "Опублікувати"}
            </button>
          </td>
        </tr>
      ))}
    </TableShell>
  );
}

const ACTIONS: Record<string, string> = {
  "user.update": "Змінено користувача", "movie.update": "Змінено фільм", "model.retrain": "Запущено перенавчання",
};

function Audit() {
  const q = useQuery({ queryKey: ["admin", "audit"], queryFn: api.admin.audit });
  if (q.error) return <ErrorState error={q.error} />;
  if (!q.data) return <Skeleton className="h-64" />;
  if (!q.data.length) return <EmptyState title="Записів ще немає" text="Тут з'являться зміни ролей, каталогу та запуски перенавчання." />;
  return (
    <ul className="card divide-y divide-ink-800 text-sm">
      {q.data.map((a) => (
        <li key={a.id} className="flex flex-wrap items-baseline justify-between gap-2 px-5 py-3">
          <span>
            {ACTIONS[a.action] ?? a.action} {a.target && <span className="text-fog-500">{a.target}</span>}
            {Object.keys(a.details).length > 0 && <code className="ml-3 text-xs text-fog-400">{JSON.stringify(a.details)}</code>}
          </span>
          <span className="text-xs text-fog-500">{a.admin ?? "—"} · {dateTime(a.created_at)}</span>
        </li>
      ))}
    </ul>
  );
}

function TableShell({ query, onQuery, placeholder, list, page, onPage, head, children, extra, error }: {
  query: string; onQuery: (v: string) => void; placeholder: string; head: string[]; children: ReactNode; extra?: ReactNode; error: Error | null;
  list: { data?: { total: number; size: number }; isFetching: boolean; error: Error | null }; page: number; onPage: (p: number) => void;
}) {
  if (list.error) return <ErrorState error={list.error} />;
  const pages = list.data ? Math.max(1, Math.ceil(list.data.total / list.data.size)) : 1;
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-4">
        <input className="input max-w-sm" value={query} onChange={(e) => onQuery(e.target.value)} placeholder={placeholder} aria-label={placeholder} />
        {extra}
        {list.isFetching && <Spinner className="text-fog-500" />}
      </div>
      {error && <p className="mb-4 text-sm text-red-300">{error.message}</p>}
      <div className="card overflow-x-auto">
        <table className="w-full min-w-[640px] text-sm">
          <thead>
            <tr className="border-b border-ink-700 text-left text-xs text-fog-500">
              {head.map((h, i) => <th key={i} className={clsx("py-3 font-normal", i === 0 || i === head.length - 1 ? "px-5" : "px-3")}>{h}</th>)}
            </tr>
          </thead>
          <tbody>{children}</tbody>
        </table>
        {list.data?.total === 0 && <p className="p-6 text-center text-sm text-fog-500">Нічого не знайдено</p>}
      </div>
      {pages > 1 && (
        <div className="mt-4 flex items-center justify-end gap-3 text-sm text-fog-400">
          <button className="btn-quiet" disabled={page <= 1} onClick={() => onPage(page - 1)}>Назад</button>
          {page} з {pages}
          <button className="btn-quiet" disabled={page >= pages} onClick={() => onPage(page + 1)}>Далі</button>
        </div>
      )}
    </div>
  );
}
