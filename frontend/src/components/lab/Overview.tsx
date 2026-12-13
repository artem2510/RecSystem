import type { ReactNode } from "react";
import type { ModelInfo, OnlineMetrics } from "../../api/types";
import { count, FACTORS, pct } from "../../lib/format";
import { Skeleton, Stat } from "../ui";
import { Block, Formula } from "./shared";

export function Architecture({ model }: { model?: ModelInfo }) {
  return (
    <Block
      id="arch"
      eyebrow="Архітектура"
      title="Гібридна модель з адаптивними вагами"
      note="Підсумкова релевантність фільму i для користувача u у контексті c — зважена сума чотирьох стандартизованих складових. Ваги не фіксовані: вони залежать від того, скільки система знає про користувача."
    >
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-4">
          <Formula>
            r̂(u,i,c) = α′·C(u,i) + β′·CF(u,i) + γ·E(i,c) + δ′·Q(i)
            <br />
            α<sub>u</sub> = α·κ<sub>α</sub>/(n+κ<sub>α</sub>), β<sub>u</sub> = β·n/(n+κ), δ<sub>u</sub> = δ·κ<sub>q</sub>/(n+κ<sub>q</sub>)
            <br />
            (α′,β′,δ′) = (1−γ)·(α<sub>u</sub>,β<sub>u</sub>,δ<sub>u</sub>) / (α<sub>u</sub>+β<sub>u</sub>+δ<sub>u</sub>)
          </Formula>
          <ul className="space-y-3 text-sm text-fog-300">
            <li><b style={{ color: FACTORS.content.color }}>C</b> — контентна схожість: косинус між профілем користувача та ембедингом опису фільму (Sentence-BERT, 384 виміри) + жанрова схильність.</li>
            <li><b style={{ color: FACTORS.collaborative.color }}>CF</b> — колаборативна фільтрація: implicit ALS (Hu, Koren, Volinsky, 2008) з fold-in нового користувача без перенавчання.</li>
            <li><b style={{ color: FACTORS.emotion.color }}>E</b> — емоційна відповідність: 9-вимірний емоційний профіль фільму порівнюється з цільовим профілем обраного настрою.</li>
            <li><b style={{ color: FACTORS.quality.color }}>Q</b> — пріор якості: байєсівська середня оцінка × перцентиль популярності. Домінує для нових користувачів і згасає з кожною оцінкою.</li>
          </ul>
        </div>
        <div className="card p-6">
          <div className="eyebrow mb-4">Поточний стан моделі</div>
          {!model ? <Skeleton className="h-48" /> : (
            <dl className="grid grid-cols-2 gap-x-6 gap-y-4 text-sm">
              <Dd k="Латентних факторів iALS" v={model.ials_factors} />
              <Dd k="Факторів MF (оцінки)" v={model.mf_factors} />
              <Dd k="Розмір ембедингу" v={model.embedding_dim} />
              <Dd k="SBERT у пам'яті" v={model.sbert_loaded ? "так" : "завантажується…"} />
              <Dd k="Навчено" v={new Date(model.trained_at).toLocaleString("uk")} />
              <Dd k="Час навчання" v={`${model.train_seconds.toFixed(1)} с`} />
              <Dd k="Оцінок у моделі" v={model.ratings.toLocaleString("uk")} />
              <Dd k="Щільність" v={pct(model.density, 2)} />
              <div className="col-span-2">
                <dt className="text-fog-500">Базові ваги</dt>
                <dd className="mt-1 font-mono text-xs text-fog-200">
                  {Object.entries(model.weights).map(([k, v]) => `${k}=${v}`).join("  ")}
                </dd>
              </div>
            </dl>
          )}
          <p className="mt-5 text-[11px] text-fog-500">Модель донавчається у фоновому потоці кожні 25 нових оцінок у застосунку.</p>
        </div>
      </div>
    </Block>
  );
}

const Dd = ({ k, v }: { k: string; v: ReactNode }) => (
  <div><dt className="text-fog-500">{k}</dt><dd className="mt-0.5 text-fog-100">{v}</dd></div>
);

export function Online({ data, ctxName }: { data?: OnlineMetrics; ctxName: (c: string) => string }) {
  return (
    <Block
      id="online"
      eyebrow="Онлайн-метрики"
      title="Як система працює з реальними користувачами застосунку"
      note="Зібрано з журналу рекомендацій та подій взаємодії. CTR — частка показаних у підбірці фільмів, на які користувач перейшов. Історія демо-акаунта згенерована синтетично для демонстрації; реальні сесії додаються до неї в міру використання."
    >
      {!data ? <Skeleton className="h-32" /> : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
            <Stat label="Користувачів" value={data.app_users} />
            <Stat label="Сесій рекомендацій" value={data.sessions} hint={count(data.impressions, "показ", "покази", "показів")} />
            <Stat label="CTR" value={pct(data.ctr, 1)} hint={count(data.clicks, "перехід", "переходи", "переходів")} />
            <Stat label="Оцінено після рекомендації" value={data.rated_after_recommendation} hint={data.mean_rating_of_recommended ? `середня ${data.mean_rating_of_recommended.toFixed(2)}★` : undefined} />
            <Stat label="Затримка відповіді" value={`${Math.round(data.latency_ms.p50)} мс`} hint={`p95 ${Math.round(data.latency_ms.p95)} мс`} />
          </div>
          {Object.keys(data.contexts).length > 0 && (
            <div className="mt-4 flex flex-wrap gap-2 text-xs">
              {Object.entries(data.contexts).sort((a, b) => b[1] - a[1]).map(([c, n]) => (
                <span key={c} className="chip">{ctxName(c)} · {n}</span>
              ))}
            </div>
          )}
        </>
      )}
    </Block>
  );
}
