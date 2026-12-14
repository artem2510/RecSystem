import clsx from "clsx";
import { LogOut, Menu, X } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from "react-router-dom";
import type { User } from "../api/types";
import { useAuth } from "../lib/auth";
import { C } from "../lib/palette";
import { EmptyState, Spinner } from "./ui";

export function Logo() {
  return (
    <Link to="/" className="flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className="h-7 w-7">
        <rect width="32" height="32" rx="8" fill={C.ink800} />
        <path d="M9 23V9h7.5a4.5 4.5 0 0 1 0 9H13l6 5" fill="none" stroke={C.gold400} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span className="font-display text-xl tracking-tight">Ракурс</span>
    </Link>
  );
}

type NavItem = { to: string; label: string; show: (u: User | null) => boolean };
const NAV: NavItem[] = [
  { to: "/discover", label: "Підбірка", show: Boolean },
  { to: "/catalog", label: "Каталог", show: () => true },
  { to: "/together", label: "Разом", show: Boolean },
  { to: "/profile", label: "Мій профіль", show: Boolean },
  { to: "/lab", label: "Дослідження", show: () => true },
  { to: "/premium", label: "Premium", show: (u) => !u?.premium },
  { to: "/admin", label: "Адмін", show: (u) => u?.role === "admin" },
];

export function Layout() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const items = NAV.filter((n) => n.show(user));

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-40 border-b border-ink-800/80 bg-ink-950/85 backdrop-blur-md">
        <div className="container-page flex h-16 items-center justify-between gap-6">
          <Logo />
          <nav className="hidden items-center gap-1 md:flex">
            {items.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                className={({ isActive }) =>
                  clsx("rounded-full px-4 py-2 text-sm transition-colors", isActive ? "bg-ink-800 text-fog-100" : "text-fog-400 hover:text-fog-100")
                }
              >
                {n.label}
              </NavLink>
            ))}
          </nav>
          <div className="hidden items-center gap-2 md:flex">
            {user ? (
              <>
                <Link to="/account" className="max-w-[160px] truncate text-sm text-fog-400 hover:text-fog-100" title="Акаунт">{user.display_name}</Link>
                <button className="btn-quiet" onClick={() => { logout(); navigate("/"); }} title="Вийти">
                  <LogOut className="h-4 w-4" />
                </button>
              </>
            ) : (
              <>
                <Link to="/login" className="btn-quiet">Увійти</Link>
                <Link to="/register" className="btn-primary">Почати</Link>
              </>
            )}
          </div>
          <button className="btn-quiet md:hidden" onClick={() => setOpen((o) => !o)} aria-label="Меню">
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
        {open && (
          <div className="container-page flex flex-col gap-1 pb-4 md:hidden" onClick={() => setOpen(false)}>
            {items.map((n) => (
              <NavLink key={n.to} to={n.to} className="rounded-lg px-3 py-2.5 text-sm text-fog-300 hover:bg-ink-800">{n.label}</NavLink>
            ))}
            {user && <NavLink to="/account" className="rounded-lg px-3 py-2.5 text-sm text-fog-300 hover:bg-ink-800">Акаунт</NavLink>}
            {user ? (
              <button className="rounded-lg px-3 py-2.5 text-left text-sm text-fog-400 hover:bg-ink-800" onClick={() => { logout(); navigate("/"); }}>Вийти</button>
            ) : (
              <Link to="/login" className="rounded-lg px-3 py-2.5 text-sm text-fog-300 hover:bg-ink-800">Увійти</Link>
            )}
          </div>
        )}
      </header>
      <main className="flex-1">
        <Outlet />
      </main>
      <footer className="mt-24 border-t border-ink-800">
        <div className="container-page flex flex-col gap-4 py-10 text-xs text-fog-500 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <Logo />
            <span className="hidden sm:inline">· Рекомендаційна система з аналізом емоційного контексту</span>
          </div>
          <div className="max-w-xl leading-relaxed sm:text-right">
            Дані: MovieLens (GroupLens Research, University of Minnesota) та The Movie Database (TMDB).
            Продукт використовує TMDB API, але не схвалений і не сертифікований TMDB.
          </div>
        </div>
      </footer>
    </div>
  );
}

/** Захищений маршрут: вимагає входу (і ролі, якщо вказано); новий користувач спершу проходить онбординг. */
export function RequireAuth({ children, allowOnboarding = false, role }: { children: ReactNode; allowOnboarding?: boolean; role?: User["role"] }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading)
    return (
      <div className="flex justify-center py-32 text-fog-500">
        <Spinner />
      </div>
    );
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (!user.onboarding_completed && !allowOnboarding) return <Navigate to="/onboarding" replace />;
  if (role && user.role !== role) return <div className="container-page py-24"><EmptyState title="Недостатньо прав" /></div>;
  return <>{children}</>;
}
