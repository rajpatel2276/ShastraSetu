import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import ShastraCrest from "../components/ShastraCrest";
import { ArrowLeft, AlertCircle } from "lucide-react";

export default function SignupPage() {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("Researcher");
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
      loginWithSession(data.token, data.user);
      navigate("/app");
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
              <h1 className="text-2xl font-bold text-[#23150B]">Create Account</h1>
              <p className="font-skeuo-mono text-xs text-[#6B4E31]">Register your ShastraSetu desk</p>
            </div>
          </div>

          {error && (
            <div className="mb-5 p-3 bg-rose-100 border border-rose-400 rounded text-xs font-semibold text-rose-900 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block font-bold text-xs uppercase tracking-wider text-[#4A3523] mb-1.5">
                Full Name
              </label>
              <input
                type="text"
                required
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
                Password (min 6 chars)
              </label>
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full skeuo-well focus:outline-none px-3.5 py-2.5 font-skeuo-mono text-xs text-[#23150B]"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-3 mt-2 skeuo-brass-btn font-bold text-xs uppercase tracking-wider cursor-pointer disabled:opacity-50"
            >
              {submitting ? "Creating..." : "Create & Open Desk"}
            </button>
          </form>

          <p className="mt-6 pt-5 border-t border-[#C8B48E] text-center text-xs text-[#4A3523]">
            Already registered?{" "}
            <Link to="/login" className="font-bold text-[#854D0E] underline">
              Sign In
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}