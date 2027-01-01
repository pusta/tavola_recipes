import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router";

import { ApiError, type ImportProblem, importRecipe } from "./api";
import { Field } from "./Field";
import { Icon } from "./Icon";
import { explain, Notice } from "./Notice";
import { useTitle } from "./useLoad";

type Problem = { text: string } | { duplicateOf: string };

function describe(error: unknown): Problem {
  const problem = error instanceof ApiError ? (error.body as ImportProblem | undefined) : undefined;
  if (problem?.code === "duplicate" && problem.recipe_id) return { duplicateOf: problem.recipe_id };
  if (error instanceof ApiError && [422, 502].includes(error.status)) {
    return { text: "We couldn’t read this page. Check the link or enter the recipe by hand." };
  }
  return { text: explain(error) };
}

export function ImportScreen() {
  useTitle("Import from link");
  const navigate = useNavigate();
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      const imported = await importRecipe(url.trim());
      // Nothing is saved yet: the editor shows the draft for review.
      navigate("/recipes/new", { state: { imported } });
    } catch (error) {
      setProblem(describe(error));
      setBusy(false);
    }
  }

  return (
    <form className="recipe-form" onSubmit={submit}>
      <h1>Import from link</h1>
      <Field
        label="Paste a recipe link"
        type="url"
        inputMode="url"
        placeholder="https://"
        value={url}
        onChange={(event) => setUrl(event.target.value)}
        maxLength={2000}
        required
        autoFocus
      />

      {problem && "text" in problem && <Notice>{problem.text}</Notice>}
      {problem && "duplicateOf" in problem && (
        <Notice>
          This link is already in your cookbook.{" "}
          <Link to={`/recipes/${problem.duplicateOf}`}>Open the saved recipe</Link>
        </Notice>
      )}

      <div className="actions">
        <button className="tv-button" type="submit" disabled={busy}>
          <Icon name="import" />
          {busy ? "Reading the page" : "Import recipe"}
        </button>
        <Link className="quiet-button" to="/recipes/new">
          Enter it by hand
        </Link>
      </div>

      <section className="stack-tight aside">
        <h2>Moving from another app?</h2>
        <p>
          Bring your whole cookbook over at once.{" "}
          <Link to="/recipes/import/mealie">Import a Mealie backup</Link>
        </p>
      </section>
    </form>
  );
}
