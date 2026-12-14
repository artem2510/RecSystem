import { type ChangeEvent, type FormEvent, type InputHTMLAttributes, type ReactNode, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Spinner } from "../components/ui";
import { useAuth } from "../lib/auth";

function AuthShell({ title, subtitle, children, footer }: {
  title: string; subtitle: string; children: ReactNode; footer: ReactNode;
}) {
  return (
    <div className="container-page flex justify-center py-16 sm:py-24">
      <div className="w-full max-w-sm animate-fade-up">
        <h1 className="h-display text-4xl">{title}</h1>
        <p className="mt-2 text-sm text-fog-400">{subtitle}</p>
        <div className="mt-8">{children}</div>
        <div className="mt-6 text-sm text-fog-400">{footer}</div>
      </div>
    </div>
  );
}

function Field({ label, ...props }: { label: string } & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-medium text-fog-400">{label}</span>
      <input className="input" {...props} />
    </label>
  );
}

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from;
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const u = await login(email, password);
      navigate(u.onboarding_completed ? from ?? "/discover" : "/onboarding");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Помилка входу");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell
      title="З поверненням"
      subtitle="Увійдіть, щоб отримати персональну підбірку."
      footer={<>Немає акаунта? <Link to="/register" className="text-gold-300 hover:underline">Зареєструватися</Link></>}
    >
      <form onSubmit={submit} className="space-y-4">
        <Field label="Email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <Field label="Пароль" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-300">{error}</div>}
        <button className="btn-primary w-full py-3" disabled={busy}>{busy && <Spinner />}Увійти</button>
      </form>
      <button
        type="button"
        onClick={() => { setEmail("demo@rakurs.app"); setPassword("kino-vechir-2026"); }}
        className="mt-4 w-full rounded-xl border border-dashed border-ink-700 px-4 py-3 text-left text-xs text-fog-400 transition-colors hover:border-ink-600 hover:text-fog-300"
      >
        Демо-акаунт з історією переглядів: <span className="text-fog-100">demo@rakurs.app</span> / <span className="text-fog-100">kino-vechir-2026</span>
      </button>
    </AuthShell>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register(form.email, form.password, form.name);
      navigate("/onboarding");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Помилка реєстрації");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell
      title="Створити акаунт"
      subtitle="Дві хвилини на налаштування — і система вже знатиме ваш смак."
      footer={<>Вже маєте акаунт? <Link to="/login" className="text-gold-300 hover:underline">Увійти</Link></>}
    >
      <form onSubmit={submit} className="space-y-4">
        <Field label="Ім'я" required maxLength={80} value={form.name} onChange={set("name")} />
        <Field label="Email" type="email" autoComplete="email" required value={form.email} onChange={set("email")} />
        <Field label="Пароль (щонайменше 15 символів, можна фразу)" type="password" autoComplete="new-password" required minLength={15} maxLength={128} value={form.password} onChange={set("password")} />
        {error && <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-300">{error}</div>}
        <button className="btn-primary w-full py-3" disabled={busy}>{busy && <Spinner />}Продовжити</button>
      </form>
    </AuthShell>
  );
}
