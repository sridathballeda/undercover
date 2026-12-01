import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api } from "./api";
import { Problem } from "./StatusBadge";
import type { DocumentContents } from "./types";
import { useData } from "./useData";

function Contents({ document }: Readonly<{ document: DocumentContents }>) {
  return (
    <div>
      <h3>
        {document.title}, version{" "}
        <span className="mono">{document.version}</span>
      </h3>
      <ol>
        {document.sections.map((section) => (
          <li key={section.number} value={Number(section.number)}>
            {section.title}
          </li>
        ))}
      </ol>
    </div>
  );
}

export function InstructionsPage() {
  const { data: instructions, failed } = useData(api.instructions);
  const { data: documents } = useData(api.documents);

  if (failed) return <Problem />;

  return (
    <>
      <h1>The agent's instructions</h1>
      <p className="muted">
        The agent running the queue works from the first set of instructions.
        Each claim agent works from the second, followed by the contents of the
        policy wording and the claims manual, whose sections it looks up as it
        needs them. They're read only.
      </p>
      <div className="stack">
        {instructions && (
          <>
            <section className="panel markdown" aria-label="Running the queue">
              <Markdown remarkPlugins={[remarkGfm]}>
                {instructions.queue}
              </Markdown>
            </section>
            <section className="panel markdown" aria-label="Working a claim">
              <Markdown remarkPlugins={[remarkGfm]}>
                {instructions.claim}
              </Markdown>
            </section>
          </>
        )}
        {documents && (
          <section
            className="panel markdown"
            aria-label="The documents the agent looks up"
          >
            <h2>The documents the agent looks up</h2>
            {documents.map((document) => (
              <Contents key={document.document_id} document={document} />
            ))}
          </section>
        )}
      </div>
    </>
  );
}
