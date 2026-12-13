import clsx from "clsx";
import { Star } from "lucide-react";
import { useState } from "react";

/** Рейтинг 0.5–5 з кроком у пів зірки (FR-03). */
export function StarRating({ value, onChange, size = 22, readOnly }: {
  value: number | null; onChange?: (v: number) => void; size?: number; readOnly?: boolean;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const shown = hover ?? value ?? 0;
  return (
    <div className="flex items-center gap-0.5" onMouseLeave={() => setHover(null)} role="radiogroup" aria-label="Оцінка">
      {[1, 2, 3, 4, 5].map((i) => {
        const fill = shown >= i ? 1 : shown >= i - 0.5 ? 0.5 : 0;
        return (
          <div key={i} className="relative" style={{ width: size, height: size }}>
            <Star className="absolute inset-0 text-ink-600" style={{ width: size, height: size }} strokeWidth={1.5} />
            <div className="absolute inset-0 overflow-hidden" style={{ width: `${fill * 100}%` }}>
              <Star className="fill-gold-400 text-gold-400" style={{ width: size, height: size }} strokeWidth={1.5} />
            </div>
            {!readOnly &&
              [i - 0.5, i].map((v, half) => (
                <button
                  key={v}
                  type="button"
                  aria-label={`${v} з 5`}
                  className={clsx("absolute top-0 h-full w-1/2", half ? "right-0" : "left-0")}
                  onMouseEnter={() => setHover(v)}
                  onClick={() => onChange?.(v)}
                />
              ))}
          </div>
        );
      })}
    </div>
  );
}
