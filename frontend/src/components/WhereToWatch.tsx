import { useQuery } from "@tanstack/react-query";
import { ExternalLink, MonitorPlay } from "lucide-react";
import { useState } from "react";
import { api } from "../api/client";
import type { WatchProvider } from "../api/types";
import { useAuth } from "../lib/auth";
import { providerLogo } from "../lib/format";
import { Skeleton } from "./ui";

const REGION_KEY = "rakurs.region";
const regionNames = new Intl.DisplayNames(["uk"], { type: "region" });
const regionName = (code: string) => regionNames.of(code) ?? code;

/** FR-22: легальні сервіси, де фільм можна подивитися в обраній країні (дані JustWatch через TMDB). */
export function WhereToWatch({ movieId }: { movieId: number }) {
  const { user } = useAuth();
  const [region, setRegion] = useState(() => localStorage.getItem(REGION_KEY) ?? "UA");
  const q = useQuery({
    queryKey: ["watch", movieId, region],
    queryFn: () => api.watch(movieId, region),
    staleTime: 60 * 60 * 1000,
  });

  const choose = (code: string) => {
    localStorage.setItem(REGION_KEY, code);
    setRegion(code);
  };
  const open = (p: WatchProvider) => {
    if (user) api.event({ event_type: "watch_click", movie_id: movieId, value: p.id, context: region });
  };

  const d = q.data;
  const regions = d ? [...new Set([region, ...d.regions])].sort((a, b) => regionName(a).localeCompare(regionName(b), "uk")) : [region];

  return (
    <section className="card p-6" aria-labelledby="where-to-watch">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div id="where-to-watch" className="eyebrow flex items-center gap-2">
          <MonitorPlay className="h-4 w-4 text-gold-400" /> Де подивитися
        </div>
        {d?.status !== "unavailable" && (
          <label className="flex items-center gap-2 text-xs text-fog-500">
            Країна
            <select className="input h-9 !w-48 py-1 text-sm" value={region} onChange={(e) => choose(e.target.value)}>
              {regions.map((r) => <option key={r} value={r}>{regionName(r)}</option>)}
            </select>
          </label>
        )}
      </div>

      {q.isPending && <div className="mt-5 flex gap-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-14 w-40" />)}</div>}

      {(q.error || d?.status === "unavailable") && (
        <p className="mt-4 text-sm text-fog-400">Не вдалося отримати дані про сервіси перегляду. Спробуйте пізніше.</p>
      )}

      {d?.status === "none" && (
        <p className="mt-4 text-sm text-fog-400">
          У країні «{regionName(region)}» фільм зараз не пропонує жоден легальний онлайн-сервіс.
          {d.regions.length > 0 && " Оберіть іншу країну, щоб побачити, де він доступний."}
        </p>
      )}

      {d?.status === "ok" && d.link && (
        <div className="mt-5 space-y-5">
          {d.groups.map((g) => (
            <div key={g.type}>
              <div className="text-xs text-fog-500">{g.label}</div>
              <ul className="mt-2 flex flex-wrap gap-2.5">
                {g.providers.map((p) => (
                  <li key={p.id}>
                    <a
                      href={d.link!}
                      target="_blank"
                      rel="noopener noreferrer"
                      onClick={() => open(p)}
                      className="flex items-center gap-2.5 rounded-xl border border-ink-700 bg-ink-800 py-1.5 pl-1.5 pr-3.5 text-sm transition-colors hover:border-gold-500/50 hover:bg-ink-700"
                      title={`${p.name}: ${g.label.toLowerCase()}`}
                    >
                      {p.logo_path
                        ? <img src={providerLogo(p.logo_path)} alt="" className="h-9 w-9 rounded-lg bg-ink-700" loading="lazy" />
                        : <span className="h-9 w-9 rounded-lg bg-ink-700" />}
                      {p.name}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          <a href={d.link} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 text-xs text-fog-400 hover:text-fog-200">
            Усі пропозиції й ціни <ExternalLink className="h-3 w-3" />
          </a>
        </div>
      )}

      {d && d.status !== "unavailable" && (
        <p className="mt-5 text-[11px] text-fog-500">Дані про доступність: JustWatch. Перелік може відрізнятися від актуального.</p>
      )}
    </section>
  );
}
