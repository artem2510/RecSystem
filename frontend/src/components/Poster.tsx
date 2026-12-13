import clsx from "clsx";
import { Film } from "lucide-react";
import { useState } from "react";
import { poster } from "../lib/format";

export function Poster({ path, title, size = "w342", className }: {
  path: string | null; title: string; size?: "w185" | "w342" | "w500" | "w780"; className?: string;
}) {
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const src = poster(path, size);
  return (
    <div className={clsx("relative aspect-[2/3] overflow-hidden rounded-xl bg-ink-800", className)}>
      {src && !failed ? (
        <img
          src={src}
          alt={title}
          loading="lazy"
          onLoad={() => setLoaded(true)}
          onError={() => setFailed(true)}
          className={clsx("h-full w-full object-cover transition-opacity duration-500", loaded ? "opacity-100" : "opacity-0")}
        />
      ) : (
        <div className="flex h-full w-full flex-col items-center justify-center gap-2 p-3 text-center text-fog-500">
          <Film className="h-6 w-6" strokeWidth={1.5} />
          <span className="text-xs leading-snug">{title}</span>
        </div>
      )}
      {!loaded && src && !failed && <div className="skeleton absolute inset-0" />}
    </div>
  );
}
