import React from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ArrowRight, Scale, CheckCircle2, XCircle, Highlighter } from "lucide-react";

export default function LandingPage() {
  const { user } = useAuth();

  return (
    <div className="min-h-screen bg-[#FAF7F0] bg-dot-grid text-[#111111] flex flex-col justify-between p-4 sm:p-8">
      {/* Top Floating Brand & Auth Bar */}
      <header className="max-w-6xl w-full mx-auto bg-white brutal-card px-5 py-3.5 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 bg-[#FFE600] border-2 border-[#111111] flex items-center justify-center">
            <Scale className="w-4 h-4 stroke-[2.5]" />
          </div>
          <span className="font-bold text-lg tracking-tight">ShastraSetu</span>
        </div>

        <div className="flex items-center gap-3">
          {user ? (
            <Link
              to="/app"
              className="brutal-btn bg-[#FFE600] px-4 py-2 font-bold text-xs uppercase tracking-wider flex items-center gap-2"
            >
              Open App <ArrowRight className="w-4 h-4" />
            </Link>
          ) : (
            <>
              <Link
                to="/login"
                className="px-3.5 py-2 font-bold text-xs uppercase tracking-wider hover:underline"
              >
                Log In
              </Link>
              <Link
                to="/signup"
                className="brutal-btn bg-[#FFE600] px-4 py-2 font-bold text-xs uppercase tracking-wider flex items-center gap-1.5"
              >
                Sign Up <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </>
          )}
        </div>
      </header>

      {/* Center Split Hero */}
      <main className="max-w-6xl w-full mx-auto my-12 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
        <div className="lg:col-span-7 space-y-6">
          <div className="inline-block bg-[#A7F3D0] border-2 border-[#111111] px-3 py-1 font-brutal-mono text-xs font-bold uppercase">
            Cross-Document Evidence Engine
          </div>

          <h1 className="text-4xl sm:text-6xl font-bold leading-[1.05] tracking-tight">
            Verify any claim with{" "}
            <span className="bg-[#FFE600] px-2 border-2 border-[#111111] inline-block -rotate-1">
              highlighted proof
            </span>{" "}
            from your PDFs.
          </h1>

          <p className="text-base sm:text-lg text-zinc-800 max-w-xl font-medium leading-relaxed">
            Upload treatises, isolate specific documents, pit supporting quotes against refuting
            evidence, and inspect yellow-highlighted page snapshots—with zero hallucinations.
          </p>

          <div className="flex flex-wrap items-center gap-4 pt-2">
            <Link
              to={user ? "/app" : "/signup"}
              className="brutal-btn bg-[#FFE600] px-6 py-3.5 font-bold text-sm uppercase tracking-wider flex items-center gap-2"
            >
              {user ? "Launch Workbench" : "Get Started Free"}
              <ArrowRight className="w-4 h-4 stroke-[2.5]" />
            </Link>

            {!user && (
              <Link
                to="/login"
                className="brutal-btn bg-white px-6 py-3.5 font-bold text-sm uppercase tracking-wider"
              >
                Sign In
              </Link>
            )}
          </div>
        </div>

        {/* Interactive Visual Preview Card */}
        <div className="lg:col-span-5">
          <div className="bg-white brutal-card p-6 space-y-4">
            <div className="flex items-center justify-between border-b-2 border-[#111111] pb-3">
              <span className="font-brutal-mono text-xs font-bold uppercase">LIVE VERDICT PREVIEW</span>
              <span className="bg-[#34D399] border-2 border-[#111111] px-2 py-0.5 font-brutal-mono text-[11px] font-bold">
                SUPPORTED
              </span>
            </div>

            <div className="bg-[#FAF7F0] border-2 border-[#111111] p-3 font-brutal-mono text-xs">
              “Anvikshaki is held to be the lamp of all sciences and the means of all
              actions.”
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="bg-[#ECFDF5] border-2 border-[#111111] p-3">
                <div className="flex items-center gap-1.5 font-bold text-xs text-emerald-900 mb-1">
                  <CheckCircle2 className="w-4 h-4" /> PRO EVIDENCE
                </div>
                <p className="font-brutal-mono text-[11px] text-zinc-800">
                  Exact page & quote matched via Hybrid RRF.
                </p>
              </div>

              <div className="bg-[#FFF1F2] border-2 border-[#111111] p-3">
                <div className="flex items-center gap-1.5 font-bold text-xs text-rose-900 mb-1">
                  <XCircle className="w-4 h-4" /> CONTRA CHECK
                </div>
                <p className="font-brutal-mono text-[11px] text-zinc-800">
                  Cross-examined across all scoped treatises.
                </p>
              </div>
            </div>

            <div className="bg-[#FEF9C3] border-2 border-[#111111] p-3 flex items-center justify-between">
              <div className="flex items-center gap-2 font-bold text-xs">
                <Highlighter className="w-4 h-4" />
                <span>PyMuPDF Page Proof Rendered</span>
              </div>
              <span className="font-brutal-mono text-[11px] font-bold underline">p.14</span>
            </div>
          </div>
        </div>
      </main>

      {/* Clean Feature Strip Footer */}
      <footer className="max-w-6xl w-full mx-auto grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white brutal-card-sm px-4 py-3 flex items-center justify-between">
          <span className="font-bold text-xs uppercase">Hybrid Search</span>
          <span className="font-brutal-mono text-xs bg-[#DBEAFE] border border-[#111111] px-2 py-0.5">
            CLIP + BM25
          </span>
        </div>
        <div className="bg-white brutal-card-sm px-4 py-3 flex items-center justify-between">
          <span className="font-bold text-xs uppercase">Visual Grounding</span>
          <span className="font-brutal-mono text-xs bg-[#FFE600] border border-[#111111] px-2 py-0.5">
            Yellow Highlights
          </span>
        </div>
        <div className="bg-white brutal-card-sm px-4 py-3 flex items-center justify-between">
          <span className="font-bold text-xs uppercase">Edge Execution</span>
          <span className="font-brutal-mono text-xs bg-[#A7F3D0] border border-[#111111] px-2 py-0.5">
            0 MiB VRAM
          </span>
        </div>
      </footer>
    </div>
  );
}