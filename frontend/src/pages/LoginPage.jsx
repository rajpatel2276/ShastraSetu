import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ArrowLeft, AlertCircle, Scale } from "lucide-react";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const { loginWithSession } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const res = await fetch("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password })
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || "Authentication failed.");
        return;
      }
      loginWithSession(data.token, data.user);
      navigate("/app");
    } catch (err) {
      setError(err.message || "Network error.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#E6E9EF] text-[#1E2430] flex flex-col justify-center items-center p-4">
      <div className="w-full max-w-md">
        <Link
          to="/"
          className="neu-btn inline-flex items-center gap-2 px-4 py-2 text-xs font-bold text-slate-700 mb-6"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back
        </Link>

        <div className="neu-flat p-8">
          <div className="flex items-center gap-3 mb-6">
            <div className="w-11 h-11 neu-inset-sm flex items-center justify-center text-indigo-600">
              <Scale className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight">Welcome Back</h1>
              <p className="font-neu-mono text-xs text-slate-500">Sign in to ShastraSetu</p>
            </div>
          </div>

          {error && (
            <div className="mb-5 p-3 neu-inset-sm text-xs font-semibold text-rose-600 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block font-bold text-xs text-slate-600 mb-1.5">Email Address</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full neu-inset-sm focus:outline-none focus:ring-2 focus:ring-indigo-500/40 px-4 py-3 font-neu-mono text-xs text-slate-800"
              />
            </div>

            <div>
              <label className="block font-bold text-xs text-slate-600 mb-1.5">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full neu-inset-sm focus:outline-none focus:ring-2 focus:ring-indigo-500/40 px-4 py-3 font-neu-mono text-xs text-slate-800"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-3.5 mt-2 neu-btn-primary font-bold text-xs uppercase tracking-wider cursor-pointer disabled:opacity-50"
            >
              {submitting ? "Signing In..." : "Sign In"}
            </button>
          </form>

          <p className="mt-6 pt-5 border-t border-slate-300/70 text-center text-xs text-slate-600">
            New here?{" "}
            <Link to="/signup" className="font-bold text-indigo-600 hover:underline">
              Create an account
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}