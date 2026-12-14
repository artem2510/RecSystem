import { useMutation, useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { Plus, Users, X } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { GroupMovie } from "../api/types";
import { GridSkeleton } from "../components/MovieCard";
import { Poster } from "../components/Poster";
import { PremiumBadge, TasteCodeCard, TrialButton } from "../components/Premium";
import { ContextIcon, EmptyState, ErrorState, Meter, Spinner } from "../components/ui";
import { useAuth } from "../lib/auth";

const MAX_FRIENDS = 3;


export default function TogetherPage() {
  const { user } = useAuth();
  const premium = Boolean(user?.premium);

  return (
    <div className="container-page py-12">
      <div className="flex items-center gap-3">
        <div className="eyebrow">Разом</div>
        <PremiumBadge />
      </div>
      <h1 className="h-display mt-3 max-w-3xl text-4xl sm:text-5xl">Один фільм, який сподобається всім</h1>
      <p className="mt-4 max-w-2xl text-fog-400">
        Додайте коди смаку друзів чи партнера. Система порахує прогноз для кожного окремо й обере фільми,
        де ніхто не залишиться незадоволеним, — а не просто те, що подобається більшості.
      </p>

      <div className="mt-10 grid gap-6 lg:grid-cols-[1fr_340px]">
        {premium ? <GroupBuilder /> : <Teaser />}
        <aside className="space-y-6">
          <TasteCodeCard />
          <HowItWorks />
        </aside>
      </div>
    </div>
  );
}

function GroupBuilder() {
  const [friends, setFriends] = useState<{ code: string; display_name: string }[]>([]);
  const [code, setCode] = useState("");
  const [context, setContext] = useState<string | null>(null);
  const tax = useQuery({ queryKey: ["taxonomy"], queryFn: api.taxonomy });
  const add = useMutation({
    mutationFn: api.groupMember,
    onSuccess: (m) => {
      setFriends((f) => (f.some((x) => x.code === m.code) ? f : [...f, m]));
      setCode("");
    },
  });
  const recs = useMutation({ mutationFn: api.together });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (code.trim()) add.mutate(code.trim());
  };
  const run = () => recs.mutate({ codes: friends.map((f) => f.code), context, limit: 12 });

  return (
    <div className="min-w-0">
      <section className="card p-6">
        <div className="eyebrow">Компанія</div>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <span className="chip chip-active px-3.5 py-2 text-[13px]">Ви</span>
          {friends.map((f) => (
            <span key={f.code} className="chip px-3.5 py-2 text-[13px]">
              {f.display_name}
              <button aria-label={`Прибрати ${f.display_name}`} onClick={() => setFriends((x) => x.filter((y) => y.code !== f.code))}>
                <X className="h-3.5 w-3.5 text-fog-500 hover:text-fog-100" />
              </button>
            </span>
          ))}
        </div>
        {friends.length < MAX_FRIENDS && (
          <form onSubmit={submit} className="mt-4 flex max-w-md gap-2">
            <input
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="Код смаку друга, напр. K7QM-3XPA"
              aria-label="Код смаку друга"
              className="input uppercase tracking-wider placeholder:normal-case placeholder:tracking-normal"
              maxLength={12}
            />
            <button className="btn-ghost shrink-0" disabled={!code.trim() || add.isPending}>
              {add.isPending ? <Spinner /> : <Plus className="h-4 w-4" />} Додати
            </button>
          </form>
        )}
        {add.error && <p className="mt-2 text-sm text-red-300">{add.error.message}</p>}

        <div className="eyebrow mt-6">Настрій вечора</div>
        <div className="mt-3 flex flex-wrap gap-2">
          {(tax.data?.contexts ?? []).map((c) => (
            <button
              key={c.code}
              onClick={() => setContext((x) => (x === c.code ? null : c.code))}
              className={clsx("chip px-3.5 py-2 text-[13px]", context === c.code && "chip-active")}
              title={c.description}
            >
              <ContextIcon code={c.code} className="h-3.5 w-3.5" /> {c.name}
            </button>
          ))}
        </div>

        <button className="btn-primary mt-6" disabled={friends.length === 0 || recs.isPending} onClick={run}>
          {recs.isPending ? <Spinner /> : <Users className="h-4 w-4" />} Підібрати для всіх
        </button>
        {friends.length === 0 && <p className="mt-2 text-xs text-fog-500">Додайте хоча б одного друга.</p>}
      </section>

      <div className="mt-10">
        {recs.isPending && <GridSkeleton n={8} />}
        {recs.error && <ErrorState error={recs.error} />}
        {recs.data && recs.data.items.length === 0 && (
          <EmptyState title="Нічого не знайдено" text="Схоже, ви разом уже бачили все, що пасує. Спробуйте інший настрій." />
        )}
        {recs.data && recs.data.items.length > 0 && (
          <>
            <h2 className="h-display mb-6 text-2xl">Для {recs.data.strategy.members} глядачів</h2>
            <div className="grid grid-cols-2 gap-x-5 gap-y-10 sm:grid-cols-3 xl:grid-cols-4">
              {recs.data.items.map((m) => <GroupCard key={m.id} movie={m} />)}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

function GroupCard({ movie }: { movie: GroupMovie }) {
  return (
    <Link to={`/movie/${movie.id}`} className="group block animate-fade-up" style={{ animationDelay: `${movie.rank * 25}ms` }}>
      <Poster path={movie.poster_path} title={movie.title} className="ring-1 ring-ink-700/60 transition duration-300 group-hover:ring-gold-500/50" />
      <div className="mt-3 line-clamp-1 text-sm font-medium transition-colors group-hover:text-gold-300">{movie.title}</div>
      <div className="mt-0.5 text-xs text-fog-500">{movie.year} · {movie.genres.slice(0, 2).join(", ")}</div>
      <div className="mt-3 space-y-1.5" title="Місце фільму в особистому рейтингу кожного учасника та прогноз його оцінки">
        {movie.members.map((m) => (
          <div key={m.name} className="text-[11px]">
            <div className="flex justify-between gap-2 text-fog-400">
              <span className="truncate">{m.name}</span>
              <span className="shrink-0 tabular-nums text-fog-300">
                №{m.position}{m.predicted_rating !== null && ` · ★ ${m.predicted_rating.toFixed(1)}`}
              </span>
            </div>
            <Meter value={m.fit} className="mt-1 h-1" />
          </div>
        ))}
      </div>
    </Link>
  );
}

function Teaser() {
  return (
    <section className="card relative overflow-hidden p-8">
      <div className="pointer-events-none absolute -right-16 -top-16 h-56 w-56 rounded-full bg-gold-500/10 blur-3xl" />
      <h2 className="h-display text-2xl">Кінопідбір для компанії — у Premium</h2>
      <ul className="mt-5 space-y-3 text-sm text-fog-300">
        <li>До чотирьох людей: ви й троє друзів за їхніми кодами смаку.</li>
        <li>Для кожного фільму видно, наскільки він пасує кожному з вас.</li>
        <li>Фільми, які хтось уже бачив або приховав, не пропонуються.</li>
        <li>Можна задати спільний настрій вечора.</li>
      </ul>
      <div className="mt-7 flex flex-wrap items-center gap-3">
        <TrialButton />
        <Link to="/premium" className="btn-quiet">Що ще дає Premium</Link>
      </div>
      <p className="mt-4 text-xs text-fog-500">Друзям Premium не потрібен: достатньо, щоб у них був код смаку.</p>
    </section>
  );
}

function HowItWorks() {
  return (
    <section className="card p-6 text-sm leading-relaxed text-fog-400">
      <div className="eyebrow mb-3">Як це працює</div>
      Для кожного учасника модель окремо рахує персональну оцінку всього каталогу. Підсумок — це середнє, змішане
      з оцінкою найменш задоволеного учасника (стратегія «середнє без нещасних»). Тому фільм, який трьом дуже
      подобається, а четвертому зовсім не пасує, опиниться нижче за той, що добре підходить усім.
    </section>
  );
}
