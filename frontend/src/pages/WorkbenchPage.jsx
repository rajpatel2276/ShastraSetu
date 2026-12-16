import React, { useState, useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import ShastraCrest from "../components/ShastraCrest";
import {
  parseSections,
  detectVerdictStatus,
  formatDocDisplayName
} from "../utils/debateParser";
import {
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
  Paperclip,
  Copy,
  Check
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

function CitationText({ text, artifactLookup, onOpenSlide, onHoverSlide }) {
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
          onMouseEnter={() => onHoverSlide && onHoverSlide(slideIdx)}
          onMouseLeave={() => onHoverSlide && onHoverSlide(null)}
          title={`Inspect ${docName}, Page ${pageNum}`}
          className="inline-flex items-center gap-1 px-1.5 py-0.5 mx-0.5 bg-[#FEF08A] hover:bg-[#FDE047] text-[#422006] border border-[#B45309] rounded shadow-xs font-bold text-[11px] font-skeuo-mono cursor-pointer transition-transform hover:-translate-y-0.5"
        >
          <span>
            {formatDocDisplayName(docName).slice(0, 22)}, p.{pageNum}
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
  const { user, logout, authFetch } = useAuth();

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
  const [copiedField, setCopiedField] = useState(null);

  // Visual Citations & Lightbox Modal State
  const [artifacts, setArtifacts] = useState([]);
  const [artifactLookup, setArtifactLookup] = useState({});
  const [isRenderingArtifacts, setIsRenderingArtifacts] = useState(false);
  const [modalIndex, setModalIndex] = useState(null);
  const [hoveredSlideIdx, setHoveredSlideIdx] = useState(null);

  const loadDocuments = async (autoSelectNew = true) => {
    try {
      const res = await authFetch("/documents");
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
        const res = await authFetch("/ingestion_status");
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
      const res = await authFetch("/upload_pdf", { method: "POST", body: formData });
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
      const res = await authFetch(`/documents/${encodeURIComponent(docName)}`, { method: "DELETE" });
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

  const copyText = (field, text) => {
    if (!text) return;
    navigator.clipboard.writeText(text);
    setCopiedField(field);
    setTimeout(() => setCopiedField(null), 1600);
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
      `- **Claim (Pratijna):** "${claim}"`,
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
      setStreamError("Select at least one manuscript in the left drawer (or switch on Web Fallback).");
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
      const response = await authFetch("/evaluate_claim", {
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

            authFetch("/generate_artifact", {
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

  const verdictSeal = detectVerdictStatus(sections.verdict);

  return (
    <div className="min-h-screen skeuo-wood p-4 sm:p-6">
      <div className="max-w-7xl w-full mx-auto grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Column 1: Leather-Bound Manuscript Drawer */}
        <aside className="lg:col-span-3 space-y-4">
          <Link
            to="/"
            className="skeuo-leather rounded-lg px-4 py-3 flex items-center justify-between group"
          >
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-full skeuo-brass-btn flex items-center justify-center shrink-0">
                <ShastraCrest className="w-5 h-5" />
              </div>
              <div>
                <div className="font-bold text-base tracking-wide text-[#F7E8C8] group-hover:text-[#FDE68A] transition-colors">
                  ShastraSetu
                </div>
                <div className="font-skeuo-mono text-[10px] text-[#C8AE82]">
                  SHASTRARTHA DESK
                </div>
              </div>
            </div>
            <span className="font-skeuo-mono text-[10px] text-[#F3D17A] border border-[#6E4D32] px-2 py-0.5 rounded bg-[#21150C]">
              HOME
            </span>
          </Link>

          <div className="skeuo-folio p-5 space-y-5">
            <div className="flex items-center justify-between border-b border-[#C4AF86] pb-3">
              <h2 className="font-bold text-xs uppercase tracking-wider text-[#4A3523]">
                Manuscript Scope
              </h2>
              <span className="skeuo-well px-2.5 py-0.5 font-skeuo-mono text-xs font-bold text-[#78350F]">
                {selectedDocs.size}/{allDocs.length}
              </span>
            </div>

            <label
              htmlFor="pdfSkeuoUpload"
              className="block w-full skeuo-well hover:brightness-102 p-4 text-center cursor-pointer transition-all"
            >
              <UploadCloud className="w-6 h-6 mx-auto mb-1 text-[#854D0E]" />
              <div className="font-bold text-xs text-[#23150B]">Add PDF Treatise</div>
              <div className="font-skeuo-mono text-[10px] text-[#6B4E31] mt-0.5">
                Background CPU Indexing
              </div>
              <input
                id="pdfSkeuoUpload"
                type="file"
                accept=".pdf"
                className="hidden"
                onChange={handleUploadPDF}
              />
            </label>

            {uploadStatus && (
              <div
                className={`p-2.5 border rounded font-skeuo-mono text-[11px] font-semibold flex items-center gap-1.5 ${
                  uploadStatus.type === "error"
                    ? "bg-rose-100 border-rose-400 text-rose-900"
                    : uploadStatus.type === "success"
                    ? "bg-emerald-100 border-emerald-400 text-emerald-900"
                    : "bg-amber-100 border-amber-400 text-amber-900"
                }`}
              >
                {uploadStatus.type === "loading" && (
                  <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" />
                )}
                <span>{uploadStatus.text}</span>
              </div>
            )}

            <div>
              <div className="flex items-center justify-between mb-2.5">
                <span className="font-skeuo-mono text-[11px] font-bold uppercase text-[#6B4E31]">
                  Active Folios
                </span>
                <button
                  type="button"
                  onClick={() => setSelectedDocs(new Set(allDocs))}
                  className="font-skeuo-mono text-[11px] font-bold text-[#854D0E] underline cursor-pointer"
                >
                  Select All
                </button>
              </div>

              <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                {allDocs.length === 0 ? (
                  <p className="font-skeuo-mono text-xs text-[#6B4E31]">No manuscripts indexed.</p>
                ) : (
                  allDocs.map((doc) => (
                    <div
                      key={doc}
                      className={`flex items-center justify-between px-3 py-2 rounded border text-xs gap-2 transition-all ${
                        selectedDocs.has(doc)
                          ? "bg-[#FEF9C3]/85 border-[#B45309]/60 shadow-xs"
                          : "bg-[#EAE0CA]/60 border-[#C8B48E] opacity-70"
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
                          className="w-4 h-4 accent-[#854D0E] cursor-pointer shrink-0"
                        />
                        <span className="truncate font-skeuo-mono text-[11px] font-semibold text-[#23150B]">
                          {formatDocDisplayName(doc)}
                        </span>
                      </label>
                      <button
                        type="button"
                        onClick={() => handleDeleteDocument(doc)}
                        title="Remove manuscript"
                        className="text-[#785C42] hover:text-rose-700 cursor-pointer shrink-0"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </aside>

        {/* Column 2: Pratijna Proposition Sheet + Nirnaya Verdict + Siddhanta/Purvapaksha Folios */}
        <main className="lg:col-span-6 space-y-6">
          <div className="skeuo-parchment pl-10 pr-6 py-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="skeuo-wax-seal px-2.5 py-0.5 rounded font-skeuo-mono text-[11px] font-bold uppercase">
                  PRATIJNA • ROUND {debateHistory.length + 1}
                </span>
                <span className="font-skeuo-mono text-xs font-semibold text-[#5C3D1E]">
                  {selectedDocs.size === allDocs.length
                    ? "All Treatises"
                    : `${selectedDocs.size} Scoped`}
                </span>
              </div>

              <div className="flex items-center gap-3">
                {debateHistory.length > 0 && (
                  <button
                    type="button"
                    onClick={resetThread}
                    className="skeuo-ivory-btn px-2.5 py-1 font-bold text-[11px] uppercase flex items-center gap-1 cursor-pointer"
                  >
                    <RotateCcw className="w-3 h-3" /> New Session
                  </button>
                )}

                <button
                  type="button"
                  onClick={() => setAllowWebSearch((v) => !v)}
                  className="inline-flex items-center gap-2 cursor-pointer select-none"
                  title="Toggle live web search fallback"
                >
                  <span className="font-skeuo-mono text-[11px] font-bold text-[#4A3523]">
                    WEB FALLBACK
                  </span>
                  <span
                    className={`w-10 h-5 rounded-full p-0.5 border transition-colors flex items-center ${
                      allowWebSearch
                        ? "bg-emerald-800 border-emerald-950 justify-end"
                        : "bg-[#D5C5A3] border-[#9C8661] justify-start"
                    }`}
                  >
                    <span className="w-3.5 h-3.5 rounded-full skeuo-brass-btn block" />
                  </span>
                </button>
              </div>
            </div>

            <div className="flex flex-col sm:flex-row gap-3">
              <textarea
                rows={2}
                value={claimInput}
                onChange={(e) => setClaimInput(e.target.value)}
                placeholder={
                  debateHistory.length > 0
                    ? "Inquire further into the Nirnaya ruling..."
                    : "Inscribe a Pratijna (proposition) to examine across your manuscripts..."
                }
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    handleVerifyClaim();
                  }
                }}
                className="flex-1 skeuo-well focus:outline-none p-3 text-sm font-medium text-[#23150B] placeholder-[#8C7355] resize-none"
              />
              <button
                type="button"
                disabled={isEvaluating}
                onClick={() => handleVerifyClaim()}
                className="skeuo-brass-btn px-5 py-3 font-bold text-xs uppercase tracking-wider flex items-center justify-center gap-2 shrink-0 cursor-pointer disabled:opacity-50"
              >
                <Gavel className="w-4 h-4" />
                {isEvaluating ? "Examining..." : "Examine"}
              </button>
            </div>

            <div className="pt-2.5 border-t border-[#C8B48E] flex flex-wrap items-center gap-2">
              <span className="font-skeuo-mono text-[11px] font-bold text-[#6B4E31] flex items-center gap-1 mr-1">
                <Sparkles className="w-3.5 h-3.5 text-[#B45309]" /> Prompts:
              </span>
              {SAMPLE_CLAIMS.map((s) => (
                <button
                  key={s.label}
                  type="button"
                  disabled={isEvaluating}
                  onClick={() => handleVerifyClaim(s.text)}
                  className="skeuo-ivory-btn px-2.5 py-1 font-skeuo-mono text-[11px] font-semibold cursor-pointer"
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>

          {/* Brass Telemetry Plaque or Live Phase Status */}
          {isEvaluating ? (
            <div className="skeuo-leather rounded-md px-4 py-2.5 flex items-center gap-2.5 font-skeuo-mono text-xs text-[#F3D17A]">
              <Loader2 className="w-4 h-4 animate-spin shrink-0" />
              <span>
                Running Hybrid CLIP+BM25 Search → MiniLM Cross-Encoder Reranking → Synthesizing
                Nirnaya...
              </span>
            </div>
          ) : (
            telemetry && (
              <div className="skeuo-leather rounded-md px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 font-skeuo-mono text-xs text-[#EAD6B3]">
                <div className="flex flex-wrap items-center gap-4">
                  <span>
                    Rerank:{" "}
                    <strong className="text-[#F3D17A]">
                      {telemetry.top_rerank_score ?? "N/A"}
                    </strong>
                  </span>
                  <span>Chunks: {telemetry.chunks_retrieved ?? 0}</span>
                  <span>Figs: {telemetry.figures_retrieved ?? 0}</span>
                </div>
                <div className="text-[#C8AE82]">
                  {telemetry.ttft_s}s TTFT • {telemetry.total_s}s Total
                </div>
              </div>
            )
          )}

          {/* Prior Rounds Log */}
          {debateHistory.length > 0 && (
            <details className="skeuo-folio p-4" open>
              <summary className="font-bold text-xs uppercase tracking-wider text-[#4A3523] cursor-pointer select-none">
                Shastrartha Log ({debateHistory.length} Round{debateHistory.length > 1 ? "s" : ""})
              </summary>
              <div className="mt-3 space-y-2.5">
                {debateHistory.map((turn, i) => (
                  <div key={i} className="skeuo-well p-2.5 text-xs">
                    <div className="font-bold text-[#78350F]">
                      R{i + 1}: {turn.claim}
                    </div>
                    <div className="font-skeuo-mono text-[11px] text-[#4A3523] line-clamp-2 mt-1">
                      {turn.verdictSummary}
                    </div>
                  </div>
                ))}
              </div>
            </details>
          )}

          {/* Output Area */}
          {!hasStartedRun ? (
            <div className="skeuo-parchment pl-10 pr-6 py-10 text-center space-y-2">
              <h3 className="text-xl font-bold text-[#23150B]">Desk Ready for Examination</h3>
              <p className="font-skeuo-mono text-xs text-[#6B4E31] max-w-md mx-auto">
                Inscribe a proposition above or choose a sample prompt to weigh{" "}
                <em>Siddhanta</em> and <em>Purvapaksha</em> evidence.
              </p>
            </div>
          ) : (
            <div className="space-y-6">
              {/* Red-Ruled Nirnaya Verdict Parchment with Dynamic Wax Seal */}
              <div className="skeuo-parchment pl-10 pr-6 py-6 border-t-4 border-[#991B1B]">
                <div className="flex flex-wrap items-center justify-between gap-2 pb-3 mb-3 border-b border-[#C8B48E]">
                  <div className="flex items-center gap-2.5">
                    <span className="font-bold text-xs uppercase tracking-wider text-[#4A3523]">
                      NIRNAYA • FINAL VERDICT
                    </span>
                    {verdictSeal && (
                      <span
                        className={`${verdictSeal.sealClass} px-2.5 py-0.5 rounded-full font-skeuo-mono text-[10px] font-bold uppercase tracking-wider`}
                      >
                        {verdictSeal.sanskrit} • {verdictSeal.label}
                      </span>
                    )}
                  </div>

                  {lastEvaluation && !isEvaluating && (
                    <button
                      type="button"
                      onClick={exportReport}
                      className="skeuo-ivory-btn px-3 py-1 font-bold text-[11px] uppercase flex items-center gap-1.5 cursor-pointer"
                    >
                      <Download className="w-3.5 h-3.5" /> Export .MD
                    </button>
                  )}
                </div>

                {streamError ? (
                  <div className="font-skeuo-mono text-xs font-semibold text-rose-800">
                    {streamError}
                  </div>
                ) : (
                  <div className="text-sm sm:text-base font-medium leading-relaxed text-[#23150B] whitespace-pre-wrap">
                    <CitationText
                      text={sections.verdict}
                      artifactLookup={artifactLookup}
                      onOpenSlide={setModalIndex}
                      onHoverSlide={setHoveredSlideIdx}
                    />
                  </div>
                )}
              </div>

              {/* Siddhanta (Pro) vs Purvapaksha (Contra) Folios */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                <div className="skeuo-folio p-5 border-t-4 border-emerald-800">
                  <div className="flex items-center justify-between pb-2.5 mb-3 border-b border-[#C4AF86]">
                    <div>
                      <h4 className="font-bold text-xs uppercase tracking-wider text-emerald-950 flex items-center gap-1.5">
                        <CheckCircle2 className="w-4 h-4 text-emerald-700" /> Siddhanta
                      </h4>
                      <span className="font-skeuo-mono text-[10px] text-[#6B4E31]">
                        SUPPORTING EVIDENCE
                      </span>
                    </div>
                    {sections.supporting && (
                      <button
                        type="button"
                        onClick={() => copyText("sup", sections.supporting)}
                        title="Copy supporting citations"
                        className="skeuo-ivory-btn p-1.5 cursor-pointer"
                      >
                        {copiedField === "sup" ? (
                          <Check className="w-3.5 h-3.5 text-emerald-700" />
                        ) : (
                          <Copy className="w-3.5 h-3.5" />
                        )}
                      </button>
                    )}
                  </div>
                  <div className="font-skeuo-mono text-xs text-[#2B1D12] leading-relaxed whitespace-pre-wrap">
                    {sections.supporting ? (
                      <CitationText
                        text={sections.supporting}
                        artifactLookup={artifactLookup}
                        onOpenSlide={setModalIndex}
                        onHoverSlide={setHoveredSlideIdx}
                      />
                    ) : isEvaluating ? (
                      "Searching manuscripts..."
                    ) : (
                      "- None found in the provided context."
                    )}
                  </div>
                </div>

                <div className="skeuo-folio p-5 border-t-4 border-rose-800">
                  <div className="flex items-center justify-between pb-2.5 mb-3 border-b border-[#C4AF86]">
                    <div>
                      <h4 className="font-bold text-xs uppercase tracking-wider text-rose-950 flex items-center gap-1.5">
                        <XCircle className="w-4 h-4 text-rose-700" /> Purvapaksha
                      </h4>
                      <span className="font-skeuo-mono text-[10px] text-[#6B4E31]">
                        REFUTING EVIDENCE
                      </span>
                    </div>
                    {sections.refuting && (
                      <button
                        type="button"
                        onClick={() => copyText("ref", sections.refuting)}
                        title="Copy refuting citations"
                        className="skeuo-ivory-btn p-1.5 cursor-pointer"
                      >
                        {copiedField === "ref" ? (
                          <Check className="w-3.5 h-3.5 text-emerald-700" />
                        ) : (
                          <Copy className="w-3.5 h-3.5" />
                        )}
                      </button>
                    )}
                  </div>
                  <div className="font-skeuo-mono text-xs text-[#2B1D12] leading-relaxed whitespace-pre-wrap">
                    {sections.refuting ? (
                      <CitationText
                        text={sections.refuting}
                        artifactLookup={artifactLookup}
                        onOpenSlide={setModalIndex}
                        onHoverSlide={setHoveredSlideIdx}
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

        {/* Column 3: Researcher Pass + Highlighted Manuscript Page Folios */}
        <aside className="lg:col-span-3 space-y-4 sticky top-6">
          <div className="skeuo-leather rounded-lg px-4 py-3 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="font-bold text-xs text-[#F7E8C8] truncate">{user?.full_name}</div>
              <div className="font-skeuo-mono text-[10px] text-[#F3D17A] uppercase">
                {user?.role}
              </div>
            </div>

            <button
              type="button"
              onClick={logout}
              className="skeuo-ivory-btn px-3 py-1.5 font-bold text-[11px] uppercase flex items-center gap-1.5 shrink-0 cursor-pointer"
            >
              <LogOut className="w-3.5 h-3.5" /> Exit
            </button>
          </div>

          <div className="skeuo-folio p-5">
            <div className="flex items-center justify-between border-b border-[#C4AF86] pb-3 mb-4">
              <h3 className="font-bold text-xs uppercase tracking-wider text-[#4A3523] flex items-center gap-1.5">
                <Paperclip className="w-3.5 h-3.5 text-[#854D0E]" /> Page Folios
              </h3>
              <span className="skeuo-well px-2.5 py-0.5 font-skeuo-mono text-xs font-bold text-[#78350F]">
                {artifacts.length}
              </span>
            </div>

            <div className="space-y-4 max-h-[68vh] overflow-y-auto pr-1">
              {isRenderingArtifacts ? (
                <p className="font-skeuo-mono text-xs font-semibold text-[#6B4E31] animate-pulse">
                  Marking manuscript pages...
                </p>
              ) : artifacts.length > 0 ? (
                artifacts.map((art, idx) => (
                  <div
                    key={`${art.url}-${idx}`}
                    onClick={() => setModalIndex(idx)}
                    className={`bg-[#FAF4E6] border rounded p-2 cursor-pointer group relative shadow-xs transition-all ${
                      hoveredSlideIdx === idx
                        ? "ring-3 ring-[#D97706] border-[#B45309] scale-[1.01]"
                        : "border-[#B8A37E] hover:ring-2 hover:ring-[#B45309]"
                    }`}
                  >
                    <div className="flex items-center justify-between font-skeuo-mono text-[10px] font-bold text-[#4A3523] mb-1.5">
                      <span className="truncate max-w-[160px]">
                        {formatDocDisplayName(art.doc_name)}
                      </span>
                      <span className="text-[#854D0E]">p.{art.page}</span>
                    </div>
                    <div className="relative border border-[#B8A37E] bg-white">
                      <div className="absolute inset-0 bg-[#23150B]/45 opacity-0 group-hover:opacity-100 flex items-center justify-center transition-opacity">
                        <Expand className="w-6 h-6 text-[#FDE047]" />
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
                <p className="font-skeuo-mono text-xs text-[#6B4E31] leading-relaxed">
                  Yellow-highlighted manuscript pages appear here automatically when citations are
                  matched.
                </p>
              )}
            </div>
          </div>
        </aside>
      </div>

      {/* Fullscreen Lightbox Modal */}
      {modalIndex !== null && artifacts[modalIndex] && (
        <div
          onClick={(e) => {
            if (e.target === e.currentTarget) setModalIndex(null);
          }}
          className="fixed inset-0 bg-[#140D08]/80 backdrop-blur-xs flex items-center justify-center z-50 p-4"
        >
          <div className="skeuo-folio max-w-4xl w-full max-h-[92vh] flex flex-col overflow-hidden">
            <div className="skeuo-leather px-5 py-3 flex items-center justify-between">
              <span className="font-skeuo-mono text-xs font-bold text-[#F3D17A]">
                {formatDocDisplayName(artifacts[modalIndex].doc_name)} — Page{" "}
                {artifacts[modalIndex].page} ({modalIndex + 1}/{artifacts.length})
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() =>
                    setModalIndex((modalIndex - 1 + artifacts.length) % artifacts.length)
                  }
                  className="skeuo-ivory-btn p-1.5 cursor-pointer"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setModalIndex((modalIndex + 1) % artifacts.length)}
                  className="skeuo-ivory-btn p-1.5 cursor-pointer"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setModalIndex(null)}
                  className="skeuo-brass-btn p-1.5 ml-2 cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>
            <div className="p-4 overflow-auto flex-1 flex items-center justify-center bg-[#21160F]">
              <img
                src={`/${artifacts[modalIndex].url}`}
                alt="Highlighted Citation Page"
                className="max-h-[78vh] w-auto border-2 border-[#C8B48E] shadow-2xl"
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}