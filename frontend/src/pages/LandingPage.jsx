import React from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import ShastraCrest from "../components/ShastraCrest";
import { ArrowRight, CheckCircle2, XCircle, Highlighter, Bookmark } from "lucide-react";

export default function LandingPage() {
  const { user } = useAuth();

  return (
    <div className="min-h-screen skeuo-wood flex flex-col justify-between px-4 sm:px-10 pb-8 relative">
      {/* Top Desk Edge: Brass Corner Bookplate (Left) + Hanging Bookmark Ribbon (Right) — No Generic Navbar */}
      <div className="max-w-6xl w-full mx-auto flex items-start justify-between">
        {/* Engraved Brass Bookplate */}
        <div className="mt-6 skeuo-brass-btn px-4 py-2.5 flex items-center gap-3 select-none">
          <ShastraCrest className="w-6 h-6 text-[#2B1706]" />
          <div className="leading-tight">
            <div className="font-bold text-sm tracking-[0.14em] uppercase">SHASTRASETU</div>
            <div className="font-skeuo-mono text-[9px] tracking-widest opacity-80">
              EVIDENCE LEDGER
            </div>
          </div>
        </div>

        {/* Hanging Crimson Bookmark Ribbon */}
        <div className="flex items-start gap-3">
          {user ? (
            <Link
              to="/app"
              className="skeuo-ribbon px-5 pt-4 pb-8 text-[#FDE68A] hover:text-white font-bold text-xs uppercase tracking-wider flex flex-col items-center gap-1.5 transition-transform hover:translate-y-0.5"
            >
              <Bookmark className="w-4 h-4" />
              <span>Study Desk</span>
            </Link>
          ) : (
            <>
              <Link
                to="/login"
                className="mt-6 skeuo-ivory-btn px-4 py-2 font-bold text-xs uppercase tracking-wider"
              >
                Sign In
              </Link>
              <Link
                to="/signup"
                className="skeuo-ribbon px-5 pt-4 pb-8 text-[#FDE68A] hover:text-white font-bold text-xs uppercase tracking-wider flex flex-col items-center gap-1 transition-transform hover:translate-y-0.5"
              >
                <Bookmark className="w-4 h-4" />
                <span>Register</span>
              </Link>
            </>
          )}
        </div>
      </div>

      {/* Center Desk Spread: Red-Ruled Manuscript Sheet + Physical Specimen Folio */}
      <main className="max-w-6xl w-full mx-auto my-10 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
        <div className="lg:col-span-7 skeuo-parchment pl-10 pr-7 py-8 sm:pl-12 sm:pr-10 sm:py-10 space-y-6 relative">
          {/* Brass Corner Rivets */}
          <span className="w-2 h-2 rounded-full bg-[#B57E1D] border border-[#5C3A06] absolute top-3 right-3 shadow-xs" />
          <span className="w-2 h-2 rounded-full bg-[#B57E1D] border border-[#5C3A06] absolute bottom-3 right-3 shadow-xs" />

          <div className="inline-flex items-center gap-2 skeuo-well px-3.5 py-1 font-skeuo-mono text-xs font-semibold text-[#5C3D1E]">
            <span className="w-2 h-2 rounded-full bg-emerald-700" />
            <span>Cross-Treatise Verification Engine</span>
          </div>

          <h1 className="text-3xl sm:text-5xl font-bold leading-[1.12] text-[#23150B]">
            Examine every claim against{" "}
            <span className="bg-[#FDE047]/75 px-1.5 border-b-2 border-[#B45309]">
              highlighted folios
            </span>{" "}
            & primary sources.
          </h1>

          <p className="text-base sm:text-lg text-[#4A3523] leading-relaxed">
            Lay treatises on your study desk, isolate specific documents, weigh supporting quotes
            against refuting passages, and inspect yellow-marked manuscript pages—running 100% on
            local CPU.
          </p>

          <div className="flex flex-wrap items-center gap-4 pt-2">
            <Link
              to={user ? "/app" : "/signup"}
              className="skeuo-brass-btn px-6 py-3.5 font-bold text-xs sm:text-sm uppercase tracking-wider flex items-center gap-2"
            >
              {user ? "Open Study Desk" : "Begin Examination"}
              <ArrowRight className="w-4 h-4" />
            </Link>

            {!user && (
              <Link
                to="/login"
                className="skeuo-ivory-btn px-6 py-3.5 font-bold text-xs sm:text-sm uppercase tracking-wider"
              >
                Existing Scholar
              </Link>
            )}
          </div>
        </div>

        {/* Right Physical Specimen Folio */}
        <div className="lg:col-span-5">
          <div className="skeuo-folio p-6 space-y-4 relative">
            <div className="flex items-center justify-between border-b border-[#C4AF86] pb-3">
              <span className="font-skeuo-mono text-xs font-bold uppercase text-[#6B4E31]">
                SPECIMEN RULING
              </span>
              <span className="skeuo-wax-seal px-3 py-1 rounded-full font-skeuo-mono text-[10px] font-bold tracking-wider">
                VERIFIED
              </span>
            </div>

            <div className="skeuo-well p-4 italic text-sm text-[#2B1D12] leading-relaxed">
              “Anvikshaki is held to be the lamp of all sciences, the means of all actions,
              and the support of all laws.”
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="bg-[#FAF4E6] border border-[#C8B48E] rounded p-3.5 shadow-xs">
                <div className="flex items-center gap-1.5 font-bold text-xs text-emerald-900 mb-1">
                  <CheckCircle2 className="w-4 h-4 text-emerald-700" /> AFFIRMATIVE
                </div>
                <p className="font-skeuo-mono text-[11px] text-[#4A3523]">
                  Exact page & quote matched via Hybrid RRF.
                </p>
              </div>

              <div className="bg-[#FAF4E6] border border-[#C8B48E] rounded p-3.5 shadow-xs">
                <div className="flex items-center gap-1.5 font-bold text-xs text-rose-900 mb-1">
                  <XCircle className="w-4 h-4 text-rose-700" /> REBUTTAL
                </div>
                <p className="font-skeuo-mono text-[11px] text-[#4A3523]">
                  Cross-examined across scoped treatises.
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
          <span className="font-skeuo-mono text-xs bg-[#21150C] border border-[#6E4D32] text-[#F3D17A] px-2.5 py-0.5 rounded">
            CLIP + BM25
          </span>
        </div>
        <div className="skeuo-leather rounded-md px-4 py-3 flex items-center justify-between">
          <span className="font-bold text-xs uppercase tracking-wider text-[#EAD6B3]">
            Manuscript Proof
          </span>
          <span className="font-skeuo-mono text-xs bg-[#21150C] border border-[#6E4D32] text-[#FDE047] px-2.5 py-0.5 rounded">
            Yellow Bounding Box
          </span>
        </div>
        <div className="skeuo-leather rounded-md px-4 py-3 flex items-center justify-between">
          <span className="font-bold text-xs uppercase tracking-wider text-[#EAD6B3]">
            Local Runtime
          </span>
          <span className="font-skeuo-mono text-xs bg-[#21150C] border border-[#6E4D32] text-[#86EFAC] px-2.5 py-0.5 rounded">
            0 MiB VRAM
          </span>
        </div>
      </footer>
    </div>
  );
}