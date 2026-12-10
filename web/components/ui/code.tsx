import { cn } from "@/lib/utils";

/**
 * JSON tokens in ONE pass: a string (a key when a colon follows it), a literal or a number. Nothing inside a matched
 * string is ever scanned again, so "2026-12-07T12:07:43Z" keeps its colons and the shown text is the JSON byte for byte.
 */
const TOKEN = /("(?:[^"\\\n]|\\.)*")(\s*:)?|\b(?:true|false|null)\b|-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b/g;
const paint = (s: string, color: string) => `<span style="color:var(${color})">${s}</span>`;

/** JSON / code on the darkest surface; keys gold, strings cyan, literals white. */
export function CodeBlock({ value, className, maxHeight }: { value: unknown; className?: string; maxHeight?: number | string }) {
  const text = typeof value === "string" ? value : JSON.stringify(value, null, 2);
  // escape first (& and < are the only characters with a meaning in HTML text), then wrap the tokens unchanged
  const html = text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(TOKEN, (m: string, str?: string, colon?: string) =>
      str ? (colon ? paint(str, "--color-gold-2") + colon : paint(str, "--color-accent-2")) : paint(m, "--color-fg"),
    );
  return (
    <pre
      className={cn("mono overflow-auto rounded-lg border border-line bg-canvas p-4 text-[12.5px] leading-relaxed text-fg-3", className)}
      style={maxHeight ? { maxHeight } : undefined}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}
