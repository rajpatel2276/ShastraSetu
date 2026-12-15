export function parseSections(rawText) {
  const supMatch = rawText.split(/###\s*SUPPORTING EVIDENCE/i)[1] || "";
  const refSplit = supMatch.split(/###\s*REFUTING EVIDENCE/i);
  const supporting = (refSplit[0] || "").trim();

  const verSplit = (refSplit[1] || "").split(/###\s*FINAL VERDICT/i);
  const refuting = (verSplit[0] || "").trim();
  const verdict = (verSplit[1] || "").trim();

  return { supporting, refuting, verdict };
}

export function detectVerdictStatus(verdictText) {
  if (!verdictText) return null;
  const upper = verdictText.toUpperCase();
  if (upper.includes("PARTIALLY SUPPORTED") || upper.includes("MIXED")) {
    return {
      label: "PARTIAL",
      sanskrit: "ANSHIKA",
      sealClass: "skeuo-seal-amber"
    };
  }
  if (upper.includes("INCONCLUSIVE") || upper.includes("INSUFFICIENT")) {
    return {
      label: "INCONCLUSIVE",
      sanskrit: "ANIRNITA",
      sealClass: "skeuo-seal-slate"
    };
  }
  if (upper.includes("REFUTED") || upper.includes("CONTRADICTED") || upper.includes("FALSE")) {
    return {
      label: "REFUTED",
      sanskrit: "KHANDITA",
      sealClass: "skeuo-wax-seal"
    };
  }
  if (upper.includes("SUPPORTED") || upper.includes("CONFIRMED") || upper.includes("TRUE")) {
    return {
      label: "SUPPORTED",
      sanskrit: "SIDDHA",
      sealClass: "skeuo-seal-emerald"
    };
  }
  return {
    label: "NIRNAYA",
    sanskrit: "RULING",
    sealClass: "skeuo-wax-seal"
  };
}

export function formatDocDisplayName(filename) {
  return filename
    .replace(/^\d+\.\d+\./, "")
    .replace(/\.pdf$/i, "")
    .replace(/[_-]+/g, " ")
    .trim();
}