import React, { useState, useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import {
  Scale,
  UploadCloud,
  Trash2,
  Gavel,
  RotateCcw,
  Download,
  Expand,
  ChevronLeft,
  ChevronRight,
  X,
  LogOut,
  Loader2,
  CheckCircle2,
  XCircle,
  Sparkles,
  Globe
} from "lucide-react";

const SAMPLE_CLAIMS = [
  {
    label: "Arthashastra: Four Sciences",
    text: "According to Kautilya, what are the four sciences (Anvikshaki, Trayi, Varta, and Dandaniti) and why is Anvikshaki considered the lamp of all sciences?"
  },
  {
    label: "Nyaya: Four Pramanas",
    text: "How do the Nyaya Sutras define the four Pramanas: perception (Pratyaksha), inference (Anumana), comparison (Upamana), and verbal testimony (Sabda)?"
  },
  {
    label: "Cross-Treatise Debate",
    text: "Compare Kautilya's treatment of Anvikshaki (philosophy and logical reasoning) in governance with Gotama's definition of valid inference (Anumana) in the Nyaya Sutras."
  }
];

function parseSections(rawText) {
  const supMatch = rawText.split(/###\s*SUPPORTING EVIDENCE/i)[1] || "";
  const refSplit = supMatch.split(/###\s*REFUTING EVIDENCE/i);
  const supporting = (refSplit[0] || "").trim();

  const verSplit = (refSplit[1] || "").split(/###\s*FINAL VERDICT/i);
  const refuting = (verSplit[0] || "").trim();
  const verdict = (verSplit[1] || "").trim();

  return { supporting, refuting, verdict };
}

function CitationText({ text, artifactLookup, onOpenSlide }) {
  if (!text) return null;
  const regex = /\[([^\],\n]+\.pdf),\s*Page\s*(\d+)\]/gi;
  const parts = [];
  let lastIndex = 0;
  let match;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    const docName = match[1].trim();
    const pageNum = match[2].trim();
    const key = `${docName}::${pageNum}`;
    const slideIdx = artifactLookup[key];

    if (slideIdx !== undefined) {
      parts.push(
        <button
          key={`${key}-${match.index}`}
          type="button"
          onClick={() => onOpenSlide(slideIdx)}
          title="Open highlighted PDF page"
          className="neu-btn inline-flex items-center gap-1 px-2 py-0.5 mx-0.5 text-amber-800 font-bold text-[11px] font-neu-mono cursor-pointer"
        >
          <span>
            {docName}, p.{pageNum}
          </span>
        </button>
      );
    } else {
      parts.push(match[0]);
    }
    lastIndex = regex.lastIndex;
  }

  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }

  return <>{parts}</>;
}

export default function WorkbenchPage() {
  const { user, logout } = useAuth();

  // Document & Scope State
  const [allDocs, setAllDocs] = useState([]);
  const [selectedDocs, setSelectedDocs] = useState(new Set());
  const [uploadStatus, setUploadStatus] = useState(null);
  const pollTimerRef = useRef(null);

  // Claim & Debate Thread State
  const [claimInput, setClaimInput] = useState("");
  const [allowWebSearch, setAllowWebSearch] = useState(false);
  const [debateHistory, setDebateHistory] = useState([]);
  const [isEvaluating, setIsEvaluating] = useState(false);

  // Streaming Output & Telemetry State
  const [sections, setSections] = useState({ supporting: "", refuting: "", verdict: "" });
  const [hasStartedRun, setHasStartedRun] = useState(false);
  const [streamError, setStreamError] = useState("");
  const [telemetry, setTelemetry] = useState(null);
  const [lastEvaluation, setLastEvaluation] = useState(null);

  // Visual Citations & Lightbox Modal State
  const [artifacts, setArtifacts] = useState([]);
  const [artifactLookup, setArtifactLookup] = useState({});
  const [isRenderingArtifacts, setIsRenderingArtifacts] = useState(false);
  const [modalIndex, setModalIndex] = useState(null);

  const loadDocuments = async (autoSelectNew = true) => {
    try {
      const res = await fetch("/documents");
      const data = await res.json();
      const docs = data.documents || [];
      setAllDocs((prevDocs) => {
        const prevSet = new Set(prevDocs);
        setSelectedDocs((prevSelected) => {
          const next = new Set();
          for (const d of docs) {
            if (prevSelected.has(d) || (autoSelectNew && !prevSet.has(d))) {
              next.add(d);
            }
          }
          return next;
        });
        return docs;
      });
    } catch (err) {
      console.error("Failed to load documents:", err);
    }
  };

  useEffect(() => {
    loadDocuments(true);
    return () => {
      if (pollTimerRef.current) clearInterval(pollTimerRef.current);
    };
  }, []);

  useEffect(() => {
    const handleKey = (e) => {
      if (modalIndex === null || !artifacts.length) return;
      if (e.key === "ArrowRight") setModalIndex((i) => (i + 1) % artifacts.length);
      if (e.key === "ArrowLeft") setModalIndex((i) => (i - 1 + artifacts.length) % artifacts.length);
      if (e.key === "Escape") setModalIndex(null);
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [modalIndex, artifacts]);

  const pollIngestionStatus = (safeFilename, displayFilename) => {
    if (pollTimerRef.current) clearInterval(pollTimerRef.current);
    pollTimerRef.current = setInterval(async () => {
      try {
        const res = await fetch("/ingestion_status");
        const data = await res.json();
        const task = (data.tasks || {})[safeFilename];
        if (!task) return;

        if (task.status === "processing") {
          setUploadStatus({ type: "loading", text: `Indexing "${displayFilename}"...` });
        } else if (task.status === "complete") {
          clearInterval(pollTimerRef.current);
          pollTimerRef.current = null;
          setUploadStatus({
            type: "success",
            text: `Indexed ${task.vectors} vectors (${displayFilename})`
          });
          await loadDocuments(true);
        } else if (task.status === "error") {
          clearInterval(pollTimerRef.current);
          pollTimerRef.current = null;
          setUploadStatus({ type: "error", text: task.error || "Ingestion failed" });
        }
      } catch {
        // Keep polling
      }
    }, 2500);
  };

  const handleUploadPDF = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadStatus({ type: "loading", text: `Uploading "${file.name}"...` });

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch("/upload_pdf", { method: "POST", body: formData });
      const data = await res.json();
      if (!res.ok) {
        setUploadStatus({ type: "error", text: data.detail || "Upload failed" });
        return;
      }
      if (data.status === "processing") {
        setUploadStatus({ type: "loading", text: `Indexing "${file.name}" in background...` });
        pollIngestionStatus(data.safe_filename, file.name);
      } else {
        setUploadStatus({ type: "success", text: `Indexed ${data.vectors} vectors!` });
        await loadDocuments(true);
      }
    } catch (err) {
      setUploadStatus({ type: "error", text: err.message });
    } finally {
      e.target.value = "";
    }
  };

  const handleDeleteDocument = async (docName) => {
    try {
      const res = await fetch(`/documents/${encodeURIComponent(docName)}`, { method: "DELETE" });
      if (res.ok) {
        setSelectedDocs((prev) => {
          const next = new Set(prev);
          next.delete(docName);
          return next;
        });
        await loadDocuments(false);
      }
    } catch (err) {
      console.error("Delete failed:", err);
    }
  };

  const toggleDoc = (docName) => {
    setSelectedDocs((prev) => {
      const next = new Set(prev);
      if (next.has(docName)) next.delete(docName);
      else next.add(docName);
      return next;
    });
  };

  const resetThread = () => {
    setDebateHistory([]);
    setLastEvaluation(null);
    setArtifacts([]);
    setArtifactLookup({});
    setTelemetry(null);
    setHasStartedRun(false);
    setSections({ supporting: "", refuting: "", verdict: "" });
    setStreamError("");
  };

  const exportReport = () => {
    if (!lastEvaluation) return;
    const {
      claim,
      allowWebSearch: webUsed,
      scopedDocs,
      fullText,
      artifacts: savedArts,
      telemetry: tel,
      timestamp
    } = lastEvaluation;

    const artifactSection =
      savedArts && savedArts.length > 0
        ? "\n\n### VISUAL ARTIFACTS\n" +
          savedArts
            .map((a, i) => `- Slide ${i + 1}: \`${a.doc_name}\` (Page ${a.page}) -> \`${a.url}\``)
            .join("\n")
        : "";
    const telemetryLine = tel
      ? `- **Telemetry:** Top Rerank \`${tel.top_rerank_score ?? "N/A"}\` | Chunks \`${tel.chunks_retrieved}\` | Figs \`${tel.figures_retrieved}\` | Latency \`${tel.total_s}s\``
      : "";

    const mdContent = [
      `# ShastraSetu Verification Report`,
      `- **Evaluator:** ${user?.full_name || "Researcher"} (${user?.role || "Member"})`,
      `- **Timestamp:** ${timestamp}`,
      `- **Mode:** ${webUsed ? "Hybrid (Local PDFs + Web Fallback)" : "Strict Local PDF Verification"}`,
      `- **Scoped Sources:** ${scopedDocs.join(", ") || "None"}`,
      `- **Round:** ${debateHistory.length}`,
      telemetryLine,
      `- **Claim:** "${claim}"`,
      `\n---\n`,
      fullText.trim(),
      artifactSection
    ]
      .filter(Boolean)
      .join("\n");

    const blob = new Blob([mdContent], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const slug =
      claim
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "_")
        .replace(/^_|_$/g, "")
        .slice(0, 40) || "shastrasetu_report";
    a.href = url;
    a.download = `${slug}.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleVerifyClaim = async (overrideClaim = null) => {
    const claim = (overrideClaim !== null ? overrideClaim : claimInput).trim();
    if (!claim || isEvaluating) return;

    if (selectedDocs.size === 0 && !allowWebSearch) {
      setStreamError("Select at least one PDF source in the left panel (or enable Web Fallback).");
      setHasStartedRun(true);
      return;
    }

    const scopedList = Array.from(selectedDocs);
    const payloadHistory = debateHistory.map((t) => ({
      claim: t.claim,
      verdict: t.verdictSummary
    }));

    setIsEvaluating(true);
    setHasStartedRun(true);
    setStreamError("");
    setClaimInput("");
    setSections({ supporting: "", refuting: "", verdict: "" });
    setArtifacts([]);
    setArtifactLookup({});
    setTelemetry(null);
    setIsRenderingArtifacts(true);

    let accumulated = "";

    try {
      const response = await fetch("/evaluate_claim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          claim,
          allow_web_search: allowWebSearch,
          history: payloadHistory,
          allowed_docs: scopedList
        })
      });

      if (!response.ok) {
        const errJson = await response.json().catch(() => ({}));
        setStreamError(errJson.detail || `HTTP ${response.status}`);
        setIsRenderingArtifacts(false);
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split("\n\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const payloadStr = line.slice(6).trim();
          if (!payloadStr || payloadStr === "[DONE]") continue;

          const data = JSON.parse(payloadStr);

          if (data.type === "chunk") {
            accumulated += data.content;
            setSections(parseSections(accumulated));
          } else if (data.type === "error") {
            setStreamError(data.content);
            setIsRenderingArtifacts(false);
          } else if (data.type === "complete") {
            const finalFullText = data.full_text || accumulated;
            const parsed = parseSections(finalFullText);
            setSections(parsed);

            const telData = data.telemetry || null;
            setTelemetry(telData);

            setDebateHistory((prev) => [
              ...prev,
              {
                claim,
                verdictSummary: parsed.verdict || finalFullText.slice(0, 300)
              }
            ]);

            const evalSnapshot = {
              claim,
              allowWebSearch,
              scopedDocs: scopedList,
              fullText: finalFullText,
              artifacts: [],
              telemetry: telData,
              timestamp: new Date().toISOString()
            };
            setLastEvaluation(evalSnapshot);

            fetch("/generate_artifact", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ full_text: finalFullText, metadata: data.metadata })
            })
              .then((r) => r.json())
              .then((imgData) => {
                const lookup = {};
                const artList = imgData.artifacts || [];
                artList.forEach((art, idx) => {
                  lookup[`${art.doc_name}::${art.page}`] = idx;
                });
                setArtifactLookup(lookup);
                setArtifacts(artList);
                setLastEvaluation((prev) => (prev ? { ...prev, artifacts: artList } : prev));
              })
              .finally(() => setIsRenderingArtifacts(false));
          }
        }
      }
    } catch (err) {
      setStreamError(err.message);
      setIsRenderingArtifacts(false);
    } finally {
      setIsEvaluating(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#E6E9EF] text-[#1E2430] p-4 sm:p-6 flex flex-col gap-6">
      {/* Soft Neumorphic Top Header */}
      <header className="max-w-7xl w-full mx-auto neu-flat-sm px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
        <Link to="/" className="flex items-center gap-3">
          <div className="w-9 h-9 neu-inset-sm flex items-center justify-center text-indigo-600">
            <Scale className="w-4 h-4 stroke-[2.3]" />
          </div>
          <span className="font-bold text-lg tracking-tight">ShastraSetu</span>
        </Link>

        <div className="flex items-center gap-3">
          <div className="neu-inset-sm px-3.5 py-1.5 font-neu-mono text-xs font-semibold flex items-center gap-2 text-slate-700">
            <span>{user?.full_name}</span>
            <span className="text-indigo-600 font-bold text-[10px] uppercase">• {user?.role}</span>
          </div>

          <button
            type="button"
            onClick={logout}
            className="neu-btn px-3.5 py-2 font-bold text-xs text-rose-600 flex items-center gap-1.5 cursor-pointer"
          >
            <LogOut className="w-3.5 h-3.5" /> Sign Out
          </button>
        </div>
      </header>

      {/* Main 3-Column Sculpted Workspace */}
      <div className="max-w-7xl w-full mx-auto grid grid-cols-1 lg:grid-cols-12 gap-6 flex-1 items-start">
        {/* Column 1: Document Vault & Scope Filter */}
        <aside className="lg:col-span-3 neu-flat p-5 space-y-5">
          <div className="flex items-center justify-between pb-3 border-b border-slate-300/70">
            <h2 className="font-bold text-xs uppercase tracking-wider text-slate-600">Source PDFs</h2>
            <span className="neu-inset-sm px-2.5 py-0.5 font-neu-mono text-xs font-bold text-indigo-600">
              {selectedDocs.size}/{allDocs.length}
            </span>
          </div>

          {/* Recessed Upload Dropzone */}
          <label
            htmlFor="pdfNeuUpload"
            className="block w-full neu-inset hover:ring-2 hover:ring-indigo-500/30 p-4 text-center cursor-pointer transition-all"
          >
            <UploadCloud className="w-6 h-6 mx-auto mb-1 text-indigo-600" />
            <div className="font-bold text-xs text-slate-800">Upload PDF</div>
            <div className="font-neu-mono text-[10px] text-slate-500 mt-0.5">
              Background CPU Indexing
            </div>
            <input
              id="pdfNeuUpload"
              type="file"
              accept=".pdf"
              className="hidden"
              onChange={handleUploadPDF}
            />
          </label>

          {uploadStatus && (
            <div
              className={`p-3 neu-inset-sm font-neu-mono text-[11px] font-semibold flex items-center gap-1.5 ${
                uploadStatus.type === "error"
                  ? "text-rose-600"
                  : uploadStatus.type === "success"
                  ? "text-emerald-700"
                  : "text-amber-700"
              }`}
            >
              {uploadStatus.type === "loading" && <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" />}
              <span>{uploadStatus.text}</span>
            </div>
          )}

          {/* Checkbox List */}
          <div>
            <div className="flex items-center justify-between mb-2.5">
              <span className="font-neu-mono text-[11px] font-bold uppercase text-slate-500">
                Active Scope
              </span>
              <button
                type="button"
                onClick={() => setSelectedDocs(new Set(allDocs))}
                className="font-neu-mono text-[11px] font-bold text-indigo-600 hover:underline cursor-pointer"
              >
                Select All
              </button>
            </div>

            <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
              {allDocs.length === 0 ? (
                <p className="font-neu-mono text-xs text-slate-500">No PDFs uploaded yet.</p>
              ) : (
                allDocs.map((doc) => (
                  <div
                    key={doc}
                    className={`flex items-center justify-between px-3 py-2.5 text-xs gap-2 transition-all ${
                      selectedDocs.has(doc) ? "neu-flat-sm" : "neu-inset-sm opacity-65"
                    }`}
                  >
                    <label
                      className="flex items-center gap-2 min-w-0 flex-1 cursor-pointer select-none"
                      title={doc}
                    >
                      <input
                        type="checkbox"
                        checked={selectedDocs.has(doc)}
                        onChange={() => toggleDoc(doc)}
                        className="w-4 h-4 accent-indigo-600 cursor-pointer shrink-0"
                      />
                      <span className="truncate font-neu-mono text-[11px] font-semibold text-slate-800">
                        {doc}
                      </span>
                    </label>
                    <button
                      type="button"
                      onClick={() => handleDeleteDocument(doc)}
                      title="Delete PDF"
                      className="text-slate-400 hover:text-rose-600 cursor-pointer shrink-0"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                ))
              )}
            </div>
          </div>
        </aside>

        {/* Column 2: Claim Input + Verdict + Pro/Contra Evidence */}
        <main className="lg:col-span-6 space-y-6">
          {/* Claim Input Card */}
          <div className="neu-flat p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="neu-inset-sm px-3 py-1 font-neu-mono text-xs font-bold text-indigo-600">
                  ROUND {debateHistory.length + 1}
                </span>
                <span className="font-neu-mono text-xs font-semibold text-slate-600">
                  {selectedDocs.size === allDocs.length
                    ? "All Sources"
                    : `${selectedDocs.size} Scoped`}
                </span>
              </div>

              <div className="flex items-center gap-2.5">
                {debateHistory.length > 0 && (
                  <button
                    type="button"
                    onClick={resetThread}
                    className="neu-btn px-3 py-1.5 font-bold text-[11px] text-slate-700 flex items-center gap-1 cursor-pointer"
                  >
                    <RotateCcw className="w-3 h-3" /> New Thread
                  </button>
                )}

                <label className="neu-btn inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold text-slate-700 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={allowWebSearch}
                    onChange={(e) => setAllowWebSearch(e.target.checked)}
                    className="accent-indigo-600 cursor-pointer"
                  />
                  <Globe className="w-3.5 h-3.5 text-indigo-600" />
                  <span>Web Fallback</span>
                </label>
              </div>
            </div>

            <div className="flex flex-col sm:flex-row gap-3">
              <textarea
                rows={2}
                value={claimInput}
                onChange={(e) => setClaimInput(e.target.value)}
                placeholder={
                  debateHistory.length > 0
                    ? "Ask a follow-up question..."
                    : "Enter a claim to verify against your documents..."
                }
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    handleVerifyClaim();
                  }
                }}
                className="flex-1 neu-inset focus:outline-none focus:ring-2 focus:ring-indigo-500/40 p-3.5 text-sm font-medium text-slate-800 placeholder-slate-400 resize-none"
              />
              <button
                type="button"
                disabled={isEvaluating}
                onClick={() => handleVerifyClaim()}
                className="neu-btn-primary px-6 py-3 font-bold text-xs uppercase tracking-wider flex items-center justify-center gap-2 shrink-0 cursor-pointer disabled:opacity-50"
              >
                <Gavel className="w-4 h-4" />
                {isEvaluating ? "Checking..." : "Verify"}
              </button>
            </div>

            {/* Quick Sample Prompts */}
            <div className="pt-2 border-t border-slate-300/70 flex flex-wrap items-center gap-2">
              <span className="font-neu-mono text-[11px] font-bold text-slate-500 flex items-center gap-1 mr-1">
                <Sparkles className="w-3.5 h-3.5 text-indigo-600" /> Try:
              </span>
              {SAMPLE_CLAIMS.map((s) => (
                <button
                  key={s.label}
                  type="button"
                  disabled={isEvaluating}
                  onClick={() => handleVerifyClaim(s.text)}
                  className="neu-btn px-3 py-1 font-neu-mono text-[11px] font-semibold text-slate-700 hover:text-indigo-600 cursor-pointer"
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>

          {/* Grounding Telemetry Strip */}
          {telemetry && (
            <div className="neu-flat-sm px-5 py-3 flex flex-wrap items-center justify-between gap-3 font-neu-mono text-xs font-semibold text-slate-700">
              <div className="flex flex-wrap items-center gap-4">
                <span>
                  Rerank: <strong className="text-indigo-600">{telemetry.top_rerank_score ?? "N/A"}</strong>
                </span>
                <span>Chunks: {telemetry.chunks_retrieved ?? 0}</span>
                <span>Figs: {telemetry.figures_retrieved ?? 0}</span>
              </div>
              <div className="text-slate-500">
                {telemetry.ttft_s}s TTFT • {telemetry.total_s}s Total
              </div>
            </div>
          )}

          {/* Prior Rounds Timeline */}
          {debateHistory.length > 0 && (
            <details className="neu-flat-sm p-4" open>
              <summary className="font-bold text-xs uppercase tracking-wider text-slate-600 cursor-pointer select-none">
                Conversation History ({debateHistory.length} Round{debateHistory.length > 1 ? "s" : ""})
              </summary>
              <div className="mt-3 space-y-2.5">
                {debateHistory.map((turn, i) => (
                  <div key={i} className="neu-inset-sm p-3 text-xs">
                    <div className="font-bold text-indigo-700">
                      R{i + 1}: {turn.claim}
                    </div>
                    <div className="font-neu-mono text-[11px] text-slate-600 line-clamp-2 mt-1">
                      {turn.verdictSummary}
                    </div>
                  </div>
                ))}
              </div>
            </details>
          )}

          {/* Output Area */}
          {!hasStartedRun ? (
            <div className="neu-flat p-10 text-center space-y-2">
              <h3 className="text-xl font-bold text-slate-800">Ready to Verify Claims</h3>
              <p className="font-neu-mono text-xs text-slate-500 max-w-md mx-auto">
                Enter any claim above or click one of the preset buttons to compare supporting and
                refuting passages.
              </p>
            </div>
          ) : (
            <div className="space-y-6">
              {/* Final Verdict Box */}
              <div className="neu-flat p-6 border-l-4 border-indigo-600">
                <div className="flex items-center justify-between pb-3 mb-3 border-b border-slate-300/70">
                  <h3 className="font-bold text-xs uppercase tracking-wider text-indigo-600">
                    Final Verdict
                  </h3>
                  {lastEvaluation && !isEvaluating && (
                    <button
                      type="button"
                      onClick={exportReport}
                      className="neu-btn px-3 py-1 font-bold text-[11px] text-slate-700 flex items-center gap-1.5 cursor-pointer"
                    >
                      <Download className="w-3.5 h-3.5" /> Export .MD
                    </button>
                  )}
                </div>

                {streamError ? (
                  <div className="font-neu-mono text-xs font-semibold text-rose-600">
                    {streamError}
                  </div>
                ) : (
                  <div className="text-sm sm:text-base font-medium leading-relaxed text-slate-800 whitespace-pre-wrap">
                    <CitationText
                      text={sections.verdict}
                      artifactLookup={artifactLookup}
                      onOpenSlide={setModalIndex}
                    />
                  </div>
                )}
              </div>

              {/* Pro vs Contra Grid */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                <div className="neu-flat p-5 border-t-4 border-emerald-500">
                  <h4 className="font-bold text-xs uppercase tracking-wider text-emerald-700 flex items-center gap-1.5 pb-2.5 mb-3 border-b border-slate-300/70">
                    <CheckCircle2 className="w-4 h-4" /> Supporting Evidence
                  </h4>
                  <div className="font-neu-mono text-xs text-slate-700 leading-relaxed whitespace-pre-wrap">
                    {sections.supporting ? (
                      <CitationText
                        text={sections.supporting}
                        artifactLookup={artifactLookup}
                        onOpenSlide={setModalIndex}
                      />
                    ) : isEvaluating ? (
                      "Searching documents..."
                    ) : (
                      "- None found in the provided context."
                    )}
                  </div>
                </div>

                <div className="neu-flat p-5 border-t-4 border-rose-500">
                  <h4 className="font-bold text-xs uppercase tracking-wider text-rose-700 flex items-center gap-1.5 pb-2.5 mb-3 border-b border-slate-300/70">
                    <XCircle className="w-4 h-4" /> Refuting Evidence
                  </h4>
                  <div className="font-neu-mono text-xs text-slate-700 leading-relaxed whitespace-pre-wrap">
                    {sections.refuting ? (
                      <CitationText
                        text={sections.refuting}
                        artifactLookup={artifactLookup}
                        onOpenSlide={setModalIndex}
                      />
                    ) : isEvaluating ? (
                      "Checking counter-evidence..."
                    ) : (
                      "- None found in the provided context."
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}
        </main>

        {/* Column 3: Highlighted PDF Page Proofs */}
        <aside className="lg:col-span-3 neu-flat p-5 sticky top-6">
          <div className="flex items-center justify-between pb-3 mb-4 border-b border-slate-300/70">
            <h3 className="font-bold text-xs uppercase tracking-wider text-slate-600">Page Proofs</h3>
            <span className="neu-inset-sm px-2.5 py-0.5 font-neu-mono text-xs font-bold text-emerald-700">
              {artifacts.length}
            </span>
          </div>

          <div className="space-y-4 max-h-[72vh] overflow-y-auto pr-1">
            {isRenderingArtifacts ? (
              <p className="font-neu-mono text-xs font-semibold text-slate-500 animate-pulse">
                Highlighting PDF pages...
              </p>
            ) : artifacts.length > 0 ? (
              artifacts.map((art, idx) => (
                <div
                  key={`${art.url}-${idx}`}
                  onClick={() => setModalIndex(idx)}
                  className="neu-flat-sm p-2.5 cursor-pointer group relative hover:ring-2 hover:ring-indigo-500/40 transition-all"
                >
                  <div className="flex items-center justify-between font-neu-mono text-[10px] font-bold text-slate-600 mb-1.5">
                    <span className="truncate max-w-[160px]">{art.doc_name}</span>
                    <span className="text-indigo-600">p.{art.page}</span>
                  </div>
                  <div className="relative rounded-lg overflow-hidden bg-white">
                    <div className="absolute inset-0 bg-slate-900/40 opacity-0 group-hover:opacity-100 flex items-center justify-center transition-opacity">
                      <Expand className="w-6 h-6 text-white drop-shadow" />
                    </div>
                    <img
                      src={`/${art.url}`}
                      alt={`${art.doc_name} Page ${art.page}`}
                      className="w-full"
                    />
                  </div>
                </div>
              ))
            ) : (
              <p className="font-neu-mono text-xs text-slate-500 leading-relaxed">
                Yellow-highlighted PDF pages will appear here when citations are matched.
              </p>
            )}
          </div>
        </aside>
      </div>

      {/* Fullscreen Lightbox Modal */}
      {modalIndex !== null && artifacts[modalIndex] && (
        <div
          onClick={(e) => {
            if (e.target === e.currentTarget) setModalIndex(null);
          }}
          className="fixed inset-0 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center z-50 p-4"
        >
          <div className="neu-flat max-w-4xl w-full max-h-[92vh] flex flex-col overflow-hidden">
            <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-300/70">
              <span className="font-neu-mono text-xs font-bold text-indigo-700">
                {artifacts[modalIndex].doc_name} — Page {artifacts[modalIndex].page} ({modalIndex + 1}
                /{artifacts.length})
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setModalIndex((modalIndex - 1 + artifacts.length) % artifacts.length)}
                  className="neu-btn p-1.5 cursor-pointer"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setModalIndex((modalIndex + 1) % artifacts.length)}
                  className="neu-btn p-1.5 cursor-pointer"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setModalIndex(null)}
                  className="neu-btn p-1.5 ml-2 text-rose-600 cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>
            <div className="p-5 overflow-auto flex-1 flex items-center justify-center">
              <img
                src={`/${artifacts[modalIndex].url}`}
                alt="Highlighted Citation Page"
                className="max-h-[78vh] w-auto rounded-xl shadow-md"
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}