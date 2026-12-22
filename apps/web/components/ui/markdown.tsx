import ReactMarkdown from "react-markdown";
import rehypeSanitize from "rehype-sanitize";

/* Markdown is always sanitised (PRD §12): no raw HTML, no scripts, safe link schemes. */
export function Markdown({ children }: { children: string }) {
  return (
    <div className="space-y-3 [&_a]:text-action [&_a]:underline [&_code]:rounded-sm [&_code]:bg-surface [&_code]:px-1 [&_code]:font-mono [&_code]:text-[0.9em] [&_h1]:text-xl [&_h2]:text-lg [&_h3]:text-base [&_li]:ml-5 [&_ol]:list-decimal [&_pre]:overflow-x-auto [&_pre]:rounded-sm [&_pre]:bg-surface [&_pre]:p-3 [&_pre_code]:bg-transparent [&_ul]:list-disc">
      <ReactMarkdown rehypePlugins={[rehypeSanitize]}>{children}</ReactMarkdown>
    </div>
  );
}
