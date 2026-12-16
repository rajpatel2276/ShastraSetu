import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import ShastraCrest from "../components/ShastraCrest";
import { ArrowLeft, AlertCircle, MailCheck, Eye, EyeOff, RotateCw } from "lucide-react";

export default function SignupPage() {
  const [step, setStep] = useState("register"); // "register" | "verify"
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("Researcher");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [otpCode, setOtpCode] = useState("");
  const [infoBanner, setInfoBanner] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const { loginWithSession } = useAuth();
  const navigate = useNavigate();

  const handleRegister = async (e) => {
    e.preventDefault();
    setError("");
    setInfoBanner("");
    setSubmitting(true);
    try {
      const res = await fetch("/auth/signup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          full_name: fullName,
          email,
          role,
          password
        })
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || "Signup failed.");
        return;
      }
      if (data.requires_verification) {
        setStep("verify");
        if (data.dev_otp) {
          setOtpCode(data.dev_otp);
          setInfoBanner(
            `Local Dev Mode (SMTP not configured): Your 6-digit verification OTP is ${data.dev_otp}.`
          );
        } else {
          setInfoBanner(data.message);
        }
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

  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const res = await fetch("/auth/verify_email", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, otp_code: otpCode })
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || "Verification failed.");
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

  const handleResendOtp = async () => {
    setError("");
    setSubmitting(true);
    try {
      const res = await fetch("/auth/resend_otp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email })
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || "Could not resend code.");
        return;
      }
      if (data.dev_otp) {
        setOtpCode(data.dev_otp);
        setInfoBanner(`New Local Dev OTP issued: ${data.dev_otp}`);
      } else {
        setInfoBanner(data.message);
      }
    } catch (err) {
      setError(err.message || "Network error.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen skeuo-wood flex flex-col justify-center items-center p-4 py-8">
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
                {step === "register" ? "Create Account" : "Verify Email"}
              </h1>
              <p className="font-skeuo-mono text-xs text-[#6B4E31]">
                {step === "register"
                  ? "Register your ShastraSetu desk"
                  : `6-digit code sent to ${email}`}
              </p>
            </div>
          </div>

          {error && (
            <div className="mb-5 p-3 bg-rose-100 border border-rose-400 rounded text-xs font-semibold text-rose-900 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {infoBanner && (
            <div className="mb-5 p-3 bg-amber-100 border border-amber-400 rounded text-xs font-semibold text-amber-950 flex items-start gap-2">
              <MailCheck className="w-4 h-4 shrink-0 mt-0.5 text-[#854D0E]" />
              <span>{infoBanner}</span>
            </div>
          )}

          {step === "register" ? (
            <form onSubmit={handleRegister} className="space-y-4">
              <div>
                <label className="block font-bold text-xs uppercase tracking-wider text-[#4A3523] mb-1.5">
                  Full Name
                </label>
                <input
                  type="text"
                  required
                  minLength={2}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Raj Patel"
                  className="w-full skeuo-well focus:outline-none px-3.5 py-2.5 font-skeuo-mono text-xs text-[#23150B]"
                />
              </div>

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
                <label className="block font-bold text-xs uppercase tracking-wider text-[#4A3523] mb-1.5">
                  Workspace Role
                </label>
                <select
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  className="w-full skeuo-well focus:outline-none px-3.5 py-2.5 font-skeuo-mono text-xs font-semibold text-[#23150B]"
                >
                  <option value="Researcher">Researcher</option>
                  <option value="Reviewer">Reviewer</option>
                  <option value="Analyst">Analyst</option>
                </select>
              </div>

              <div>
                <label className="block font-bold text-xs uppercase tracking-wider text-[#4A3523] mb-1.5">
                  Password (8+ chars, letter + number)
                </label>
                <div className="relative">
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    minLength={8}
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
                {submitting ? "Sending Verification Code..." : "Continue to Email Verification"}
              </button>
            </form>
          ) : (
            <form onSubmit={handleVerifyOtp} className="space-y-4">
              <div>
                <label className="block font-bold text-xs uppercase tracking-wider text-[#4A3523] mb-1.5">
                  6-Digit Verification OTP
                </label>
                <input
                  type="text"
                  required
                  maxLength={6}
                  pattern="\d{6}"
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ""))}
                  placeholder="123456"
                  className="w-full skeuo-well focus:outline-none px-3.5 py-3 font-skeuo-mono text-lg tracking-[0.35em] text-center font-bold text-[#23150B]"
                />
              </div>

              <button
                type="submit"
                disabled={submitting || otpCode.length !== 6}
                className="w-full py-3 skeuo-brass-btn font-bold text-xs uppercase tracking-wider cursor-pointer disabled:opacity-50"
              >
                {submitting ? "Verifying Code..." : "Verify & Open Study Desk"}
              </button>

              <div className="flex items-center justify-between pt-2 text-xs">
                <button
                  type="button"
                  onClick={() => setStep("register")}
                  className="font-bold text-[#6B4E31] underline cursor-pointer"
                >
                  Change Email
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={handleResendOtp}
                  className="font-bold text-[#854D0E] inline-flex items-center gap-1 underline cursor-pointer"
                >
                  <RotateCw className="w-3 h-3" /> Resend Code
                </button>
              </div>
            </form>
          )}

          <p className="mt-6 pt-5 border-t border-[#C8B48E] text-center text-xs text-[#4A3523]">
            Already verified?{" "}
            <Link to="/login" className="font-bold text-[#854D0E] underline">
              Sign In
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
