import { useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import clsx from "clsx";
import type { LoadTest } from "../../api/types";
import { pct } from "../../lib/format";
import { C } from "../../lib/palette";
import { axis, chartTooltip, Stat } from "../ui";
import { Block } from "./shared";

const SLA_MS = 500;

export function LoadTestBlock({ data }: { data: LoadTest }) {
  const keys = Object.keys(data.scenarios);
  const [key, setKey] = useState(keys.includes("stress") ? "stress" : keys[0]);
  const s = data.scenarios[key];
  return (
    <Block
      id="load"
      eyebrow="Продуктивність"
      title="Поведінка під навантаженням"
      note={<>Віртуальні користувачі (VU) виконують типову суміш запитів з паузою 0.5–1.5 с. Середовище: {data.environment.server}; {data.environment.logical_cores} логічних ядер; {data.environment.note}. Вимога: p95 ≤ {SLA_MS} мс.</>}
    >
      <div className="mb-4 flex flex-wrap gap-2">
        {keys.map((k) => <button key={k} onClick={() => setKey(k)} className={clsx("chip", k === key && "chip-active")}>{data.scenarios[k].label}</button>)}
      </div>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Stat label="Запитів" value={s.requests.toLocaleString("uk")} hint={`до ${s.max_vus} VU`} />
        <Stat label="Пік" value={`${Math.round(s.peak_rps)} RPS`} hint={`середнє ${s.rps}`} />
        <Stat label="p95 / p99" value={`${Math.round(s.latency_ms.p95)} мс`} hint={`p99 ${Math.round(s.latency_ms.p99)} мс`} />
        <Stat label="Помилок" value={pct(s.error_rate, 2)} />
        <Stat label="CPU сервера" value={`${Math.round(s.cpu_percent.mean)}%`} hint={`пам'ять до ${s.memory_mb.max} МБ`} />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Chart title="Користувачі та запити за секунду" data={s.timeline} lines={[["vus", "VU", C.fog400], ["rps", "RPS", C.gold400]]} />
        <Chart title="Час відповіді p95, мс" data={s.timeline} lines={[["p95", "p95", C.rose]]} limit={SLA_MS} />
      </div>
    </Block>
  );
}

function Chart({ title, data, lines, limit }: { title: string; data: LoadTest["scenarios"][string]["timeline"]; lines: [string, string, string][]; limit?: number }) {
  return (
    <div className="card p-6">
      <div className="eyebrow mb-3">{title}</div>
      <div className="h-[240px]">
        <ResponsiveContainer>
          <LineChart data={data} margin={{ right: 12 }}>
            <CartesianGrid stroke={C.ink800} />
            <XAxis dataKey="t" {...axis} tickFormatter={(t) => `${t} с`} />
            <YAxis {...axis} width={44} />
            <Tooltip {...chartTooltip} labelFormatter={(t) => `${t}-та секунда`} />
            {lines.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} />}
            {limit && <ReferenceLine y={limit} stroke={C.fog500} strokeDasharray="5 4" label={{ value: `вимога ${limit} мс`, fill: C.fog500, fontSize: 11, position: "insideTopLeft" }} />}
            {lines.map(([k, name, color]) => <Line key={k} dataKey={k} name={name} stroke={color} strokeWidth={2} dot={false} />)}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
