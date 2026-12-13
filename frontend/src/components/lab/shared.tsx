import type { ReactNode } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { C } from "../../lib/palette";
import { axis, chartTooltip, SectionHeader } from "../ui";

export const METHOD_COLORS: Record<string, string> = {
  popularity: C.fog500,
  cbf_lsa: C.blueDeep,
  cbf_sbert: C.blue,
  mf_explicit: C.violet,
  ials: C.rose,
  hybrid_report: C.fog400,
  hybrid_const_alpha: C.slate,
  hybrid_adaptive: C.gold400,
  hybrid_mmr: C.gold300,
};

export const f3 = (x: number | null | undefined) => (x === null || x === undefined ? "—" : x.toFixed(3));

export function Block({ id, eyebrow, title, children, note }: { id: string; eyebrow: string; title: string; children: ReactNode; note?: ReactNode }) {
  return (
    <section id={id} className="mt-16 scroll-mt-24">
      <SectionHeader eyebrow={eyebrow} title={title} className="mb-4" />
      {note && <div className="mb-6 max-w-3xl text-sm leading-relaxed text-fog-400">{note}</div>}
      {children}
    </section>
  );
}

export function Formula({ children }: { children: ReactNode }) {
  return <div className="rounded-xl border border-ink-700 bg-ink-900 px-5 py-4 font-mono text-[13px] leading-relaxed text-fog-200">{children}</div>;
}

export function MiniChart({ title, data, xLabel, yLabel = "NDCG@10" }: { title: string; data: { x: number; y: number }[]; xLabel: string; yLabel?: string }) {
  return (
    <div className="card p-5">
      <div className="mb-3 text-sm text-fog-200">{title}</div>
      <div className="h-[180px]">
        <ResponsiveContainer>
          <LineChart data={data}>
            <CartesianGrid stroke={C.ink800} />
            <XAxis dataKey="x" {...axis} />
            <YAxis {...axis} width={44} domain={["auto", "auto"]} tickFormatter={(v) => v.toFixed(3)} />
            <Tooltip {...chartTooltip} formatter={(v: number) => [v.toFixed(4), yLabel]} labelFormatter={(l) => `${xLabel} = ${l}`} />
            <Line dataKey="y" stroke={C.gold400} strokeWidth={2} dot={{ r: 3 }} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
