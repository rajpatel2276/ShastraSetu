import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import ShastraCrest from "../components/ShastraCrest";
import { ArrowLeft, AlertCircle, Eye, EyeOff, CheckCircle2 } from "lucide-react";

export default function LoginPage() {
  const [mode, setMode] = useState("login"); // "login" | "forgot" | "reset"
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [newPassword, setNewPassword] = useState("");

  const [error, setError] = useState("");
  const [infoMsg, setInfoMsg] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const { loginWithSession } = useAuth();
  const navigate = useNavigate();

  const handleLogin = async (e) => {
    e.preventDefault();
    setError("");
    setInfoMsg("");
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

  const handleForgot = async (e) => {
    e.preventDefault();
    setError("");
    setInfoMsg("");
    setSubmitting(true);
    try {
      const res = await fetch("/auth/forgot_password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email })
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || "Could not send reset code.");
        return;
      }
      setMode("reset");
      if (data.dev_otp) {
        setOtpCode(data.dev_otp);
        setInfoMsg(`Local Dev Mode (SMTP not configured): Reset OTP is ${data.dev_otp}`);
      } else {
        setInfoMsg(data.message);
      }
    } catch (err) {
      setError(err.message || "Network error.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleReset = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const res = await fetch("/auth/reset_password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, otp_code: otpCode, new_password: newPassword })
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || "Password reset failed.");
        return;
      }
      setMode("login");
      setPassword("");
      setInfoMsg(data.message);
    } catch (err) {
      setError(err.message || "Network error.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen skeuo-wood flex flex-col justify-center items-center p-4">
      <div className="w-full max-w-md">
        <Link
          to="/"
          className="skeuo-ivory-btn inline-flex items-center gap-2 px-4 py-2 text-xs font-bold uppercase tracking-wider mb-6"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Return to Desk
        </Link>

        <div className="skeuo-parchment pl-10 pr-7 py-8">
          <div className="flex items-center gap-3 pb-5 mb-6 border-b border-[#C8B48E]">
            <div className="w-11 h-11 rounded-full skeuo-brass-btn flex items-center justify-center shrink-0">
              <ShastraCrest className="w-6 h-6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-[#23150B]">
                {mode === "login"
                  ? "Scholar Sign In"
                  : mode === "forgot"
                  ? "Recover Access"
                  : "Set New Password"}
              </h1>
              <p className="font-skeuo-mono text-xs text-[#6B4E31]">ShastraSetu Ledger Auth</p>
            </div>
          </div>

          {error && (
            <div className="mb-5 p-3 bg-rose-100 border border-rose-400 rounded text-xs font-semibold text-rose-900 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {infoMsg && (
            <div className="mb-5 p-3 bg-emerald-100 border border-emerald-400 rounded text-xs font-semibold text-emerald-950 flex items-start gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-emerald-700" />
              <span>{infoMsg}</span>
            </div>
          )}

          {mode === "login" && (
            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <label className="block font-bold text-xs uppercase tracking-wider text-[#4A3523] mb-1.5">
                  Email Address
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full skeuo-well focus:outline-none px-3.5 py-2.5 font-skeuo-mono text-xs text-[#23150B]"
                />
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block font-bold text-xs uppercase tracking-wider text-[#4A3523]">
                    Password
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setError("");
                      setInfoMsg("");
                      setMode("forgot");
                    }}
                    className="font-skeuo-mono text-[11px] font-bold text-[#854D0E] underline cursor-pointer"
                  >
                    Forgot Password?
                  </button>
                </div>
                <div className="relative">
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full skeuo-well focus:outline-none pl-3.5 pr-10 py-2.5 font-skeuo-mono text-xs text-[#23150B]"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-[#6B4E31] hover:text-[#23150B] cursor-pointer"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-3 mt-2 skeuo-brass-btn font-bold text-xs uppercase tracking-wider cursor-pointer disabled:opacity-50"
              >
                {submitting ? "Verifying Credentials..." : "Unlock Study Desk"}
              </button>
            </form>
          )}

          {mode === "forgot" && (
            <form onSubmit={handleForgot} className="space-y-4">
              <div>
                <label className="block font-bold text-xs uppercase tracking-wider text-[#4A3523] mb-1.5">
                  Registered Email Address
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full skeuo-well focus:outline-none px-3.5 py-2.5 font-skeuo-mono text-xs text-[#23150B]"
                />
              </div>
              <button
                type="submit"
                disabled={submitting}
                className="w-full py-3 skeuo-brass-btn font-bold text-xs uppercase tracking-wider cursor-pointer disabled:opacity-50"
              >
                {submitting ? "Sending Reset Code..." : "Send 6-Digit Reset Code"}
              </button>
              <button
                type="button"
                onClick={() => setMode("login")}
                className="w-full text-center text-xs font-bold text-[#6B4E31] underline cursor-pointer"
              >
                Back to Sign In
              </button>
            </form>
          )}

          {mode === "reset" && (
            <form onSubmit={handleReset} className="space-y-4">
              <div>
                <label className="block font-bold text-xs uppercase tracking-wider text-[#4A3523] mb-1.5">
                  6-Digit Reset OTP
                </label>
                <input
                  type="text"
                  required
                  maxLength={6}
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ""))}
                  className="w-full skeuo-well focus:outline-none px-3.5 py-2.5 font-skeuo-mono text-center tracking-widest font-bold text-sm text-[#23150B]"
                />
              </div>
              <div>
                <label className="block font-bold text-xs uppercase tracking-wider text-[#4A3523] mb-1.5">
                  New Password (8+ chars, letter + number)
                </label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full skeuo-well focus:outline-none px-3.5 py-2.5 font-skeuo-mono text-xs text-[#23150B]"
                />
              </div>
              <button
                type="submit"
                disabled={submitting}
                className="w-full py-3 skeuo-brass-btn font-bold text-xs uppercase tracking-wider cursor-pointer disabled:opacity-50"
              >
                {submitting ? "Updating Password..." : "Reset Password"}
              </button>
            </form>
          )}

          <p className="mt-6 pt-5 border-t border-[#C8B48E] text-center text-xs text-[#4A3523]">
            Need a researcher pass?{" "}
            <Link to="/signup" className="font-bold text-[#854D0E] underline">
              Create an account
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
