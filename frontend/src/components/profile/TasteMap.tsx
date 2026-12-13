import { ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import type { TasteMap } from "../../api/types";
import { C } from "../../lib/palette";
import { chartTooltip, SectionHeader, Skeleton } from "../ui";

export function TasteMapCard({ data }: { data?: TasteMap }) {
  if (!data) return <Skeleton className="h-[480px]" />;
  const bg = data.points.filter((p) => p.rating === null && !p.recommended);
  const rated = data.points.filter((p) => p.rating !== null);
  const recs = data.points.filter((p) => p.recommended);
  return (
    <div className="card p-6">
      <SectionHeader eyebrow="Карта смаку" title="Ваше місце у просторі фільмів" className="mb-2" />
      <p className="mb-4 max-w-3xl text-sm text-fog-400">
        Кожна точка — фільм, розміщений за змістом опису (проєкція SBERT-ембедингів методом головних компонент).
        Близькі точки — схожі за сюжетом фільми. Оцінені вами фільми забарвлено за оцінкою, рекомендовані виділено.
      </p>
      <div className="h-[460px]">
        <ResponsiveContainer>
          <ScatterChart margin={{ top: 10, right: 10, bottom: 10, left: 0 }}>
            <XAxis type="number" dataKey="x" hide domain={["dataMin", "dataMax"]} />
            <YAxis type="number" dataKey="y" hide domain={["dataMin", "dataMax"]} />
            <ZAxis range={[18, 18]} />
            <Tooltip
              {...chartTooltip}
              cursor={false}
              content={({ payload }) => {
                const p = payload?.[0]?.payload as TasteMap["points"][number] | undefined;
                if (!p) return null;
                return (
                  <div className="rounded-xl border border-ink-700 bg-ink-850 px-3 py-2 text-xs">
                    <div className="text-fog-100">{p.title} <span className="text-fog-500">{p.year}</span></div>
                    <div className="text-fog-500">{p.genre}{p.rating !== null && <> · ваша оцінка {p.rating}★</>}{p.recommended && " · рекомендовано"}</div>
                  </div>
                );
              }}
            />
            <Scatter data={bg} fill={C.ink500} fillOpacity={0.6} isAnimationActive={false} />
            <Scatter data={rated} isAnimationActive={false} shape={(props: { cx?: number; cy?: number; payload?: { rating: number } }) => (
              <circle cx={props.cx} cy={props.cy} r={5} fill={(props.payload?.rating ?? 0) >= 4 ? C.gold400 : (props.payload?.rating ?? 0) >= 3 ? C.fog400 : C.violet} stroke={C.ink950} strokeWidth={1} />
            )} />
            <Scatter data={recs} isAnimationActive={false} shape={(props: { cx?: number; cy?: number }) => (
              <circle cx={props.cx} cy={props.cy} r={6} fill="none" stroke={C.blue} strokeWidth={2} />
            )} />
            {data.centroid && (
              <Scatter data={[data.centroid]} isAnimationActive={false} shape={(props: { cx?: number; cy?: number }) => (
                <g>
                  <circle cx={props.cx} cy={props.cy} r={14} fill={C.gold400} fillOpacity={0.15} />
                  <circle cx={props.cx} cy={props.cy} r={5} fill={C.gold300} />
                </g>
              )} />
            )}
          </ScatterChart>
        </ResponsiveContainer>
      </div>
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-xs text-fog-400">
        <Dot c={C.gold400} l="оцінено ≥ 4★" /><Dot c={C.fog400} l="3–3.5★" /><Dot c={C.violet} l="< 3★" />
        <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full border-2" style={{ borderColor: C.blue }} />рекомендовано</span>
        <Dot c={C.gold300} l="центр вашого смаку" />
      </div>
    </div>
  );
}

const Dot = ({ c, l }: { c: string; l: string }) => (
  <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{ background: c }} />{l}</span>
);
