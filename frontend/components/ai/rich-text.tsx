import { Fragment } from "react";

function inline(text: string, keyBase: string) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((chunk, i) =>
    chunk.startsWith("**") && chunk.endsWith("**") && chunk.length > 4
      ? <strong key={`${keyBase}-${i}`} style={{ color: "var(--btc-2)" }}>{chunk.slice(2, -2)}</strong>
      : <Fragment key={`${keyBase}-${i}`}>{chunk.replace(/\*(?!\s)([^*]+)\*/g, "$1")}</Fragment>,
  );
}

/** Minimal markdown (paragraphs, bullets, bold) rendered as React nodes — never raw HTML. */
export function RichText({ text }: { text: string }) {
  const blocks = text.trim().split(/\n{2,}/);
  return (
    <>
      {blocks.map((block, b) => {
        const lines = block.split("\n");
        if (lines.every((l) => /^\s*([*-]|\d+\.)\s+/.test(l))) {
          return <ul key={b} style={{ margin: "6px 0", paddingLeft: 18 }}>{lines.map((l, i) => <li key={i} style={{ margin: "3px 0" }}>{inline(l.replace(/^\s*([*-]|\d+\.)\s+/, ""), `${b}-${i}`)}</li>)}</ul>;
        }
        return <p key={b} style={{ margin: "6px 0" }}>{lines.map((l, i) => <Fragment key={i}>{i > 0 && <br />}{inline(l.replace(/^#+\s*/, ""), `${b}-${i}`)}</Fragment>)}</p>;
      })}
    </>
  );
}
