import React from "react";

export default function ShastraCrest({ className = "w-5 h-5" }) {
  return (
    <svg
      viewBox="0 0 28 28"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      {/* Outer Sunburst / Seal Ring */}
      <circle cx="14" cy="14" r="11.5" stroke="currentColor" strokeWidth="1.8" />
      <circle
        cx="14"
        cy="14"
        r="8.5"
        stroke="currentColor"
        strokeWidth="1"
        strokeDasharray="2 2"
      />
      {/* Interlocking Open Folio & Nib */}
      <path
        d="M8.5 17.5C10.2 16.4 12.2 16.4 14 17.5C15.8 16.4 17.8 16.4 19.5 17.5V10.2C17.8 9.2 15.8 9.2 14 10.2C12.2 9.2 10.2 9.2 8.5 10.2V17.5Z"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinejoin="round"
      />
      <path d="M14 10.2V17.5" stroke="currentColor" strokeWidth="1.5" />
      {/* Top Quill / Bridge Spark */}
      <path d="M14 5.5L15.2 7.5L14 8.5L12.8 7.5L14 5.5Z" fill="currentColor" />
    </svg>
  );
}