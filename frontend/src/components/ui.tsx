import clsx from "clsx";
import { Brain, CloudRain, Coffee, Heart, Mountain, Sparkles, Sun, Zap, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { C } from "../lib/palette";

export function SectionHeader({ eyebrow, title, action, className }: {
  eyebrow?: string; title: ReactNode; action?: ReactNode; className?: string;
}) {
  return (
    <div className={clsx("mb-5 flex items-end justify-between gap-4", className)}>
      <div>
        {eyebrow && <div className="eyebrow mb-1.5">{eyebrow}</div>}
        <h2 className="h-display text-2xl sm:text-[28px]">{title}</h2>
      </div>
      {action}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx("skeleton rounded-xl", className)} />;
}

export function EmptyState({ title, text, action }: { title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="card flex flex-col items-center px-6 py-14 text-center">
      <div className="h-display text-xl">{title}</div>
      {text && <p className="mt-2 max-w-md text-sm text-fog-400">{text}</p>}
      {action && <div className="mt-6">{action}</div>}
    </div>
  );
}

export function ErrorState({ error }: { error: unknown }) {
  return (
    <EmptyState
      title="Не вдалося завантажити дані"
      text={error instanceof Error ? error.message : "Перевірте, чи запущено сервер, і спробуйте ще раз."}
    />
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="card px-5 py-4">
      <div className="eyebrow">{label}</div>
      <div className="mt-2 font-display text-[28px] leading-none tracking-tight">{value}</div>
      {hint && <div className="mt-2 text-xs text-fog-400">{hint}</div>}
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return (
    <span
      className={clsx("inline-block h-4 w-4 animate-spin rounded-full border-2 border-current border-r-transparent", className)}
      aria-hidden
    />
  );
}

const ICONS: Record<string, LucideIcon> = {
  uplifting: Sun, relax: Coffee, thrill: Zap, inspire: Mountain,
  romance: Heart, catharsis: CloudRain, escape: Sparkles, think: Brain,
};

export function ContextIcon({ code, className }: { code: string; className?: string }) {
  const Icon = ICONS[code] ?? Sparkles;
  return <Icon className={className} strokeWidth={1.75} />;
}

export function Meter({ value, color = C.gold400, className }: { value: number; color?: string; className?: string }) {
  return (
    <div className={clsx("h-1.5 w-full overflow-hidden rounded-full bg-ink-700", className)}>
      <div className="h-full rounded-full transition-[width] duration-500" style={{ width: `${Math.max(2, Math.min(100, value * 100))}%`, background: color }} />
    </div>
  );
}

export const chartTooltip = {
  contentStyle: { background: C.ink850, border: `1px solid ${C.ink700}`, borderRadius: 12, fontSize: 12, color: C.fog100 },
  itemStyle: { color: C.fog300 },
  labelStyle: { color: C.fog100, marginBottom: 4 },
  cursor: { fill: "rgba(255,255,255,0.03)" },
};

export const axis = { stroke: C.ink600, tick: { fill: C.fog500, fontSize: 11 }, tickLine: false };
