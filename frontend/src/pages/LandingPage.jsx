import React from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ArrowRight, Scale, CheckCircle2, XCircle, Highlighter } from "lucide-react";

export default function LandingPage() {
  const { user } = useAuth();

  return (
    <div className="min-h-screen skeuo-wood flex flex-col justify-between p-4 sm:p-8">
      {/* Stitched Leather Top Bar with Brass Plaque */}
      <header className="max-w-6xl w-full mx-auto skeuo-leather rounded-lg px-5 py-3.5 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-full skeuo-brass-btn flex items-center justify-center">
            <Scale className="w-4 h-4 stroke-[2.4]" />
          </div>
          <div>
            <span className="font-bold text-lg tracking-wide text-[#F7E8C8]">ShastraSetu</span>
            <span className="hidden sm:inline-block ml-3 font-skeuo-mono text-[11px] text-[#C8AE82]">
              ARCHIVAL EVIDENCE DESK
            </span>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {user ? (
            <Link
              to="/app"
              className="skeuo-brass-btn px-4 py-2 font-bold text-xs uppercase tracking-wider flex items-center gap-1.5"
            >
              Open Study Desk <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          ) : (
            <>
              <Link
                to="/login"
                className="skeuo-ivory-btn px-4 py-2 font-bold text-xs uppercase tracking-wider"
              >
                Sign In
              </Link>
              <Link
                to="/signup"
                className="skeuo-brass-btn px-4 py-2 font-bold text-xs uppercase tracking-wider flex items-center gap-1.5"
              >
                Register <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </>
          )}
        </div>
      </header>

      {/* Center Desk Spread: Left Manuscript Intro + Right Physical Folio Specimen */}
      <main className="max-w-6xl w-full mx-auto my-10 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
        <div className="lg:col-span-7 skeuo-parchment p-7 sm:p-10 space-y-6">
          <div className="inline-flex items-center gap-2 skeuo-well px-3.5 py-1 font-skeuo-mono text-xs font-semibold text-[#5C3D1E]">
            <span className="w-2 h-2 rounded-full bg-emerald-700" />
            <span>Primary Source Verification Ledger</span>
          </div>

          <h1 className="text-3xl sm:text-5xl font-bold leading-[1.12] text-[#23150B]">
            Examine every claim against{" "}
            <span className="bg-[#FDE047]/70 px-1.5 border-b-2 border-[#B45309]">
              highlighted manuscripts
            </span>{" "}
            & primary texts.
          </h1>

          <p className="text-base sm:text-lg text-[#4A3523] leading-relaxed">
            Place treatises on your desk, isolate specific sources, cross-examine supporting
            passages against refuting evidence, and inspect yellow-marked page folios—running
            entirely on local CPU.
          </p>

          <div className="flex flex-wrap items-center gap-4 pt-2">
            <Link
              to={user ? "/app" : "/signup"}
              className="skeuo-brass-btn px-6 py-3.5 font-bold text-xs sm:text-sm uppercase tracking-wider flex items-center gap-2"
            >
              {user ? "Enter Study Desk" : "Open Research Ledger"}
              <ArrowRight className="w-4 h-4" />
            </Link>

            {!user && (
              <Link
                to="/login"
                className="skeuo-ivory-btn px-6 py-3.5 font-bold text-xs sm:text-sm uppercase tracking-wider"
              >
                Sign In
              </Link>
            )}
          </div>
        </div>

        {/* Right Physical Specimen Sheet */}
        <div className="lg:col-span-5">
          <div className="skeuo-parchment p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-[#C8B48E] pb-3">
              <span className="font-skeuo-mono text-xs font-bold uppercase text-[#6B4E31]">
                VERIFICATION FOLIO
              </span>
              <span className="skeuo-wax-seal px-3 py-1 rounded-full font-skeuo-mono text-[10px] font-bold tracking-wider">
                SEALED VERDICT
              </span>
            </div>

            <div className="skeuo-well p-4 italic text-sm text-[#2B1D12] leading-relaxed">
              “Anvikshaki is held to be the lamp of all sciences, the means of all actions,
              and the support of all laws.”
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="skeuo-folio p-3.5">
                <div className="flex items-center gap-1.5 font-bold text-xs text-emerald-900 mb-1">
                  <CheckCircle2 className="w-4 h-4 text-emerald-700" /> AFFIRMATIVE
                </div>
                <p className="font-skeuo-mono text-[11px] text-[#4A3523]">
                  Exact page & passage verified via Hybrid RRF.
                </p>
              </div>

              <div className="skeuo-folio p-3.5">
                <div className="flex items-center gap-1.5 font-bold text-xs text-rose-900 mb-1">
                  <XCircle className="w-4 h-4 text-rose-700" /> REBUTTAL
                </div>
                <p className="font-skeuo-mono text-[11px] text-[#4A3523]">
                  Cross-checked across scoped treatises.
                </p>
              </div>
            </div>

            <div className="bg-[#FEF3C7] border border-[#D97706]/50 rounded px-3.5 py-2.5 flex items-center justify-between">
              <div className="flex items-center gap-2 font-bold text-xs text-[#78350F]">
                <Highlighter className="w-4 h-4 text-[#B45309]" />
                <span>PyMuPDF Yellow Highlight Proof</span>
              </div>
              <span className="font-skeuo-mono text-xs font-bold text-[#92400E]">p.14</span>
            </div>
          </div>
        </div>
      </main>

      {/* Bottom Brass & Leather Desk Plaques */}
      <footer className="max-w-6xl w-full mx-auto grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="skeuo-leather rounded-md px-4 py-3 flex items-center justify-between">
          <span className="font-bold text-xs uppercase tracking-wider text-[#EAD6B3]">
            Hybrid Retrieval
          </span>
          <span className="font-skeuo-mono text-xs bg-[#23160D] border border-[#6E4D32] text-[#F3D17A] px-2.5 py-0.5 rounded">
            CLIP + BM25
          </span>
        </div>
        <div className="skeuo-leather rounded-md px-4 py-3 flex items-center justify-between">
          <span className="font-bold text-xs uppercase tracking-wider text-[#EAD6B3]">
            Manuscript Proof
          </span>
          <span className="font-skeuo-mono text-xs bg-[#23160D] border border-[#6E4D32] text-[#FDE047] px-2.5 py-0.5 rounded">
            Yellow Bounding Box
          </span>
        </div>
        <div className="skeuo-leather rounded-md px-4 py-3 flex items-center justify-between">
          <span className="font-bold text-xs uppercase tracking-wider text-[#EAD6B3]">
            Local Runtime
          </span>
          <span className="font-skeuo-mono text-xs bg-[#23160D] border border-[#6E4D32] text-[#86EFAC] px-2.5 py-0.5 rounded">
            0 MiB VRAM
          </span>
        </div>
      </footer>
    </div>
  );
}