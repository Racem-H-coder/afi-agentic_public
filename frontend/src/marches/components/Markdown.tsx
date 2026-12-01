/**
 * Markdown rendering of the assistant's answers (GFM: tables, lists, bold, links).
 * Paragraphs and headings carry dir="auto" so a French, English, Arabic or derja paragraph aligns on its own script;
 * tables scroll horizontally inside the bubble instead of overflowing it. Raw HTML is never rendered.
 */
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { cn } from "@/lib/utils";
import { keepDigitGroups } from "@/lib/format";

const components: Components = {
  p: ({ node: _n, ...p }) => <p dir="auto" className="[unicode-bidi:plaintext]" {...p} />,
  strong: ({ node: _n, ...p }) => <strong className="font-bold text-afi-navy" {...p} />,
  a: ({ node: _n, ...p }) => <a target="_blank" rel="noreferrer" className="font-semibold text-afi-blue underline underline-offset-2" {...p} />,
  ul: ({ node: _n, ...p }) => <ul className="list-disc space-y-1 ps-5 marker:text-afi-teal" {...p} />,
  ol: ({ node: _n, ...p }) => <ol className="list-decimal space-y-1 ps-5 marker:font-semibold marker:text-afi-navy" {...p} />,
  // Lists, items and tables follow the answer's direction (the bubble is dir="auto"): an Arabic object quoted inside a
  // French list stays in line instead of flipping its bullet to the other side.
  li: ({ node: _n, ...p }) => <li {...p} />,
  h1: ({ node: _n, ...p }) => <h3 dir="auto" className="text-[15px] font-bold text-afi-navy" {...p} />,
  h2: ({ node: _n, ...p }) => <h3 dir="auto" className="text-[15px] font-bold text-afi-navy" {...p} />,
  h3: ({ node: _n, ...p }) => <h4 dir="auto" className="text-sm font-bold text-afi-navy" {...p} />,
  h4: ({ node: _n, ...p }) => <h4 dir="auto" className="text-sm font-semibold text-afi-navy" {...p} />,
  blockquote: ({ node: _n, ...p }) => <blockquote dir="auto" className="border-s-4 border-afi-teal/50 ps-3 text-muted-foreground" {...p} />,
  code: ({ node: _n, className, ...p }) => <code dir="ltr" className={cn("rounded bg-muted px-1 py-0.5 font-mono text-[12px]", className)} {...p} />,
  pre: ({ node: _n, ...p }) => <pre dir="ltr" className="overflow-x-auto rounded-lg bg-muted p-3 text-start text-[12px]" {...p} />,
  hr: () => <hr className="border-black/10" />,
  table: ({ node: _n, ...p }) => (
    <div className="-mx-1 overflow-x-auto rounded-lg ring-1 ring-black/10">
      <table className="w-full min-w-max border-collapse text-[12.5px] leading-snug" {...p} />
    </div>
  ),
  thead: ({ node: _n, ...p }) => <thead className="bg-afi-navy/[0.06]" {...p} />,
  tr: ({ node: _n, ...p }) => <tr className="border-b border-black/5 last:border-0 even:bg-muted/30" {...p} />,
  th: ({ node: _n, style: _s, ...p }) => <th className="px-3 py-2 text-start align-bottom font-bold text-afi-navy" {...p} />,
  td: ({ node: _n, style: _s, ...p }) => <td className="max-w-[28rem] px-3 py-1.5 text-start align-top" {...p} />,
};

const TABLE_ROW = /^\s*\|.*\|\s*$/;

/**
 * Layout-only pre-pass: the templates sometimes put a table right under a list item's text line
 * (« - Procédure :\n| … | … | »), which GFM reads as a paragraph. Each table block is isolated by blank lines and
 * un-indented so it renders as a table. Words and numbers are left untouched.
 */
export function isolateTables(text: string): string {
  const out: string[] = [];
  let prevRow = false;
  for (const line of text.replace(/\r\n?/g, "\n").split("\n")) {
    const row = TABLE_ROW.test(line);
    const prev = out[out.length - 1];
    if (row !== prevRow && prev !== undefined && prev.trim() !== "" && (row || line.trim() !== "")) out.push("");
    out.push(row ? line.trim() : line);
    prevRow = row;
  }
  return out.join("\n");
}

export function Markdown({ text, className }: { text: string; className?: string }) {
  return (
    <div className={cn("space-y-2.5 break-words", className)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {keepDigitGroups(isolateTables(text))}
      </ReactMarkdown>
    </div>
  );
}
