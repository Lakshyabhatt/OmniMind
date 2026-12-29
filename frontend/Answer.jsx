import { external } from "./agent";
import React, { useState } from "react";
import Markdown from "react-markdown";
import gfm from "remark-gfm";
import { BookOpen, Check, Copy, Quote } from "lucide-react";

export function Book() {
  return (
    <svg className="book" viewBox="0 0 240 142" aria-hidden="true">
      <circle cx="120" cy="68" r="47" fill="var(--tint)" />
      <g stroke="var(--accent)" fill="none" strokeLinecap="round">
        {Array.from({ length: 29 }, (_, i) => (
          <path
            key={i}
            d={"M120 45V" + (i % 2 ? 22 : 12)}
            transform={"rotate(" + (i - 14) * 6 + " 120 85)"}
            opacity=".5"
          />
        ))}
        <path
          d="M120 54q-1 13-13 14 12 1 13 15 2-14 13-15-11-1-13-14Z"
          fill="#d9a754"
          stroke="none"
        />
        {[1, -1].map((side) => (
          <g key={side} transform={"translate(120 0) scale(" + side + " 1)"}>
            <path
              d="M0 118Q36 96 84 104L75 65Q34 62 0 94Z"
              strokeWidth="3"
              fill="var(--paper)"
            />
            {Array.from({ length: 8 }, (_, i) => (
              <path
                key={i}
                d={
                  "M0 " +
                  (116 - i * 2.7) +
                  "Q23 " +
                  (96 - i * 4) +
                  " 76 " +
                  (98 - i * 5.7) +
                  "L80 102Q30 96 0 118Z"
                }
                fill="var(--paper)"
                strokeWidth="1.4"
              />
            ))}
            <path
              d="M0 95Q20 66 64 50L74 91Q34 93 0 116Z"
              fill="var(--paper)"
              strokeWidth="2"
            />
            {[0, 1, 2, 3, 4, 5].map((i) => (
              <path
                key={i}
                d={
                  "M6 " +
                  (96 + i * 2.8) +
                  "Q22 " +
                  (73 + i * 3.6) +
                  " 59 " +
                  (60 + i * 4.8)
                }
                opacity=".6"
              />
            ))}
            <path d="M94 45v12m-6-6h12M77 27v6m-3-3h6M97 91v6m-3-3h6" />
          </g>
        ))}
        <path d="M113 115Q120 125 127 115" strokeWidth="3" />
      </g>
    </svg>
  );
}

export function Answer({ text, children }) {
  const [status, setStatus] = useState("Copy");
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setStatus("Copied");
    } catch {
      setStatus("Copy manually");
      return;
    }
    setTimeout(() => setStatus("Copy"), 2000);
  }
  return (
    <div className="response">
      <strong className="flex items-center gap-2">
        <BookOpen />
        OmniMind
      </strong>
      {children ?? <Body text={text} />}
      {status === "Copy manually" && (
        <textarea
          aria-label="Answer to copy"
          className="w-full p-2"
          readOnly
          autoFocus
          onFocus={(event) => event.target.select()}
          value={text}
        />
      )}
      <button onClick={copy}>
        {status === "Copied" ? <Check /> : <Copy />}
        {status}
      </button>
    </div>
  );
}

export function Body({ text }) {
  return (
    <>
      {text
        .split(/(?<=”)\n\n|\n\n(?=[^\n]+\.pdf · Page \d+\n)/i)
        .map((block, i) => {
          const cite = block.match(
            /^([\s\S]+?)\n  (.+?\.pdf) · Page (\d+) · “([\s\S]+)”$/i,
          );
          const local = block.match(/^(.+?\.pdf) · Page (\d+)\n([\s\S]+)$/i);
          if (local)
            return (
              <div key={i}>
                <small>
                  {local[1]} · Page {local[2]}
                </small>
                <p className="whitespace-pre-wrap">{local[3]}</p>
              </div>
            );
          return (
            <div key={i}>
              <Markdown
                remarkPlugins={[gfm]}
                components={{
                  img: () => null,
                  a: ({ href, children }) => (
                    <a
                      href={external(href)}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {children}
                    </a>
                  ),
                }}
              >
                {cite ? cite[1] : block}
              </Markdown>
              {cite && (
                <details>
                  <summary>
                    <Quote size={14} />
                    {cite[2]} · Page {cite[3]}
                  </summary>
                  <p>“{cite[4]}”</p>
                </details>
              )}
            </div>
          );
        })}
    </>
  );
}
