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
    <div className="min-h-screen bg-[#FAF7F0] bg-dot-grid text-[#111111] flex flex-col justify-center items-center p-4">
      <div className="w-full max-w-md">
        <Link
          to="/"
          className="brutal-btn bg-white inline-flex items-center gap-2 px-3.5 py-2 text-xs font-bold uppercase mb-6"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back
        </Link>

        <div className="bg-white brutal-card p-8">
          <div className="flex items-center gap-3 mb-6">
            <div className="w-10 h-10 bg-[#FFE600] border-2 border-[#111111] flex items-center justify-center">
              <Scale className="w-5 h-5 stroke-[2.5]" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight">Welcome Back</h1>
              <p className="font-brutal-mono text-xs text-zinc-600">Sign in to ShastraSetu</p>
            </div>
          </div>

          {error && (
            <div className="mb-5 p-3 bg-[#FFE4E6] border-2 border-[#111111] text-xs font-bold text-rose-900 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block font-bold text-xs uppercase mb-1.5">Email Address</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full bg-[#FAF7F0] border-2 border-[#111111] focus:bg-white focus:outline-none px-3.5 py-2.5 font-brutal-mono text-xs"
              />
            </div>

            <div>
              <label className="block font-bold text-xs uppercase mb-1.5">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full bg-[#FAF7F0] border-2 border-[#111111] focus:bg-white focus:outline-none px-3.5 py-2.5 font-brutal-mono text-xs"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-3 mt-2 bg-[#FFE600] brutal-btn font-bold text-xs uppercase tracking-wider cursor-pointer disabled:opacity-50"
            >
              {submitting ? "Signing In..." : "Sign In"}
            </button>
          </form>

          <p className="mt-6 pt-5 border-t-2 border-[#111111] text-center text-xs font-medium">
            New here?{" "}
            <Link to="/signup" className="font-bold underline decoration-2">
              Create an account
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}