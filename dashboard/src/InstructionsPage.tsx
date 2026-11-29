import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api } from "./api";
import { Problem } from "./StatusBadge";
import { useData } from "./useData";

export function InstructionsPage() {
  const { data: instructions, failed } = useData(api.instructions);
  const { data: wording } = useData(api.policyWording);

  if (failed) return <Problem />;

  return (
    <>
      <h1>The agent's instructions</h1>
      <p className="muted">
        The agent gets these instructions, followed by the policy wording, at
        the start of every claim. They're read only.
      </p>
      <div className="stack">
        {instructions && (
          <section className="panel markdown" aria-label="Instructions">
            <Markdown remarkPlugins={[remarkGfm]}>{instructions.text}</Markdown>
          </section>
        )}
        {wording && (
          <section className="panel markdown" aria-label="Policy wording">
            <p className="muted">
              Policy wording, version{" "}
              <span className="mono">{wording.version}</span>
            </p>
            <Markdown remarkPlugins={[remarkGfm]}>{wording.text}</Markdown>
          </section>
        )}
      </div>
    </>
  );
}
