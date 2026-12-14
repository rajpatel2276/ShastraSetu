import React from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ArrowRight, Scale, CheckCircle2, XCircle, Highlighter } from "lucide-react";

export default function LandingPage() {
  const { user } = useAuth();

  return (
    <div className="min-h-screen bg-[#E6E9EF] text-[#1E2430] flex flex-col justify-between p-5 sm:p-8">
      {/* Top Floating Pill Header */}
      <header className="max-w-6xl w-full mx-auto neu-flat-sm px-6 py-3.5 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 neu-inset-sm flex items-center justify-center text-indigo-600">
            <Scale className="w-4 h-4 stroke-[2.3]" />
          </div>
          <span className="font-bold text-lg tracking-tight text-[#1E2430]">ShastraSetu</span>
        </div>

        <div className="flex items-center gap-3">
          {user ? (
            <Link
              to="/app"
              className="neu-btn-primary px-5 py-2 font-semibold text-xs tracking-wide flex items-center gap-2"
            >
              Open Workbench <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          ) : (
            <>
              <Link
                to="/login"
                className="neu-btn px-4 py-2 font-semibold text-xs text-slate-700 hover:text-indigo-600"
              >
                Sign In
              </Link>
              <Link
                to="/signup"
                className="neu-btn-primary px-4 py-2 font-semibold text-xs flex items-center gap-1.5"
              >
                Get Started <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </>
          )}
        </div>
      </header>

      {/* Center Hero */}
      <main className="max-w-6xl w-full mx-auto my-12 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
        <div className="lg:col-span-7 space-y-6">
          <div className="inline-flex items-center gap-2 neu-inset-sm px-4 py-1.5 font-neu-mono text-xs font-semibold text-indigo-600">
            <span className="w-2 h-2 rounded-full bg-emerald-500" />
            <span>Cross-Document Evidence Engine</span>
          </div>

          <h1 className="text-4xl sm:text-5xl lg:text-[3.5rem] font-extrabold leading-[1.1] tracking-tight text-[#1E2430]">
            Verify claims with{" "}
            <span className="text-indigo-600">highlighted proof</span> from your PDFs.
          </h1>

          <p className="text-base sm:text-lg text-slate-600 max-w-xl leading-relaxed">
            Upload treatises, isolate specific documents, pit supporting quotes against refuting
            evidence, and inspect yellow-highlighted page snapshots—with zero hallucinations.
          </p>

          <div className="flex flex-wrap items-center gap-4 pt-2">
            <Link
              to={user ? "/app" : "/signup"}
              className="neu-btn-primary px-7 py-3.5 font-bold text-sm flex items-center gap-2"
            >
              {user ? "Launch Workbench" : "Create Free Account"}
              <ArrowRight className="w-4 h-4" />
            </Link>

            {!user && (
              <Link
                to="/login"
                className="neu-btn px-7 py-3.5 font-bold text-sm text-slate-700"
              >
                Sign In
              </Link>
            )}
          </div>
        </div>

        {/* Soft Sculpted Preview Card */}
        <div className="lg:col-span-5">
          <div className="neu-flat p-6 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-300/70">
              <span className="font-neu-mono text-xs font-bold uppercase text-slate-500">
                Live Verdict Preview
              </span>
              <span className="neu-inset-sm px-3 py-1 font-neu-mono text-[11px] font-bold text-emerald-700">
                SUPPORTED
              </span>
            </div>

            <div className="neu-inset p-4 font-neu-mono text-xs text-slate-700 leading-relaxed">
              “Anvikshaki is held to be the lamp of all sciences and the means of all
              actions.”
            </div>

            <div className="grid grid-cols-2 gap-3.5">
              <div className="neu-flat-sm p-3.5">
                <div className="flex items-center gap-1.5 font-bold text-xs text-emerald-700 mb-1">
                  <CheckCircle2 className="w-4 h-4" /> PRO EVIDENCE
                </div>
                <p className="font-neu-mono text-[11px] text-slate-600">
                  Exact page & quote matched via Hybrid RRF.
                </p>
              </div>

              <div className="neu-flat-sm p-3.5">
                <div className="flex items-center gap-1.5 font-bold text-xs text-rose-600 mb-1">
                  <XCircle className="w-4 h-4" /> CONTRA CHECK
                </div>
                <p className="font-neu-mono text-[11px] text-slate-600">
                  Cross-examined across scoped sources.
                </p>
              </div>
            </div>

            <div className="neu-inset-sm px-4 py-3 flex items-center justify-between">
              <div className="flex items-center gap-2 font-semibold text-xs text-amber-700">
                <Highlighter className="w-4 h-4" />
                <span>PyMuPDF Page Proof Rendered</span>
              </div>
              <span className="font-neu-mono text-xs font-bold text-indigo-600">p.14</span>
            </div>
          </div>
        </div>
      </main>

      {/* Bottom Sculpted Spec Pills */}
      <footer className="max-w-6xl w-full mx-auto grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="neu-flat-sm px-5 py-3.5 flex items-center justify-between">
          <span className="font-bold text-xs text-slate-700">Hybrid Retrieval</span>
          <span className="neu-inset-sm font-neu-mono text-xs font-semibold text-indigo-600 px-2.5 py-1">
            CLIP + BM25
          </span>
        </div>
        <div className="neu-flat-sm px-5 py-3.5 flex items-center justify-between">
          <span className="font-bold text-xs text-slate-700">Visual Grounding</span>
          <span className="neu-inset-sm font-neu-mono text-xs font-semibold text-amber-700 px-2.5 py-1">
            Yellow Highlights
          </span>
        </div>
        <div className="neu-flat-sm px-5 py-3.5 flex items-center justify-between">
          <span className="font-bold text-xs text-slate-700">Edge Execution</span>
          <span className="neu-inset-sm font-neu-mono text-xs font-semibold text-emerald-700 px-2.5 py-1">
            0 MiB VRAM
          </span>
        </div>
      </footer>
    </div>
  );
}