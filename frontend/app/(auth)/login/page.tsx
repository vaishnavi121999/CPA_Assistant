"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useRouter } from "next/navigation";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    setLoading(true);
    try {
      const res = await api.post<{ mfa_required: boolean }>("/auth/login", { email, password });
      if (res.mfa_required) {
        setErr("MFA is enabled but not set up for seed users. Please disable MFA or set up TOTP.");
      } else {
        // Redirect to dashboard on successful login
        router.push("/intake");
      }
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "login failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto max-w-md p-8">
      <h1 className="text-2xl font-bold">CPA Assistant</h1>
      <p className="mt-2 text-slate-600">Sign in to your account</p>
      {err && <p className="mt-4 text-sm text-red-700">{err}</p>}
      <form onSubmit={handleSubmit} className="mt-6 space-y-4">
        <div>
          <label htmlFor="email" className="block text-sm font-medium text-slate-700">Email</label>
          <input
            id="email"
            className="mt-1 w-full rounded border border-slate-300 px-3 py-2 focus:border-slate-500 focus:outline-none"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="partner@johnsonsmithcpas.com"
            required
          />
        </div>
        <div>
          <label htmlFor="password" className="block text-sm font-medium text-slate-700">Password</label>
          <input
            id="password"
            className="mt-1 w-full rounded border border-slate-300 px-3 py-2 focus:border-slate-500 focus:outline-none"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Partner123!"
            required
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="w-full rounded bg-slate-900 py-2 text-white hover:bg-slate-800 disabled:bg-slate-400"
        >
          {loading ? "Signing in..." : "Sign in"}
        </button>
      </form>
      <div className="mt-6 rounded-md bg-slate-100 p-4">
        <p className="text-sm font-medium text-slate-700">Sample credentials:</p>
        <ul className="mt-2 space-y-1 text-sm text-slate-600">
          <li>partner@johnsonsmithcpas.com / Partner123!</li>
          <li>senior@johnsonsmithcpas.com / Senior123!</li>
          <li>staff@johnsonsmithcpas.com / Staff123!</li>
        </ul>
      </div>
    </main>
  );
}
