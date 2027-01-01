import { type FormEvent, useState } from "react";
import { Link } from "react-router";

import { type CookbookImport, importMealieBackup } from "./api";
import { Icon } from "./Icon";
import { explain, Notice } from "./Notice";
import { useTitle } from "./useLoad";

const count = (n: number) => (n === 1 ? "1 recipe" : `${n} recipes`);

export function MealieImportScreen() {
  useTitle("Import from Mealie");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [result, setResult] = useState<CookbookImport | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setProblem(null);
    try {
      setResult(await importMealieBackup(file));
    } catch (error) {
      setProblem(
        explain(error, {
          413: "This backup is too large to upload.",
          422: "We couldn’t read this file. Choose the .zip that Mealie made under Settings, Backups.",
        }),
      );
    } finally {
      setBusy(false);
    }
  }

  if (result) return <Result result={result} />;

  return (
    <form className="recipe-form" onSubmit={submit}>
      <h1>Import from Mealie</h1>
      <p>
        In Mealie, open Settings, then Backups, create a backup and download it. Choose that file
        here. Recipes already in your cookbook are skipped, so it’s safe to import a backup twice.
      </p>
      <p>
        Titles, descriptions, notes, sources, yields, times, ingredients, steps and photos come
        across. Mealie’s tags and categories both become tags. Ratings and favorites are not
        imported yet.
      </p>

      <div className="field">
        <label htmlFor="backup">Mealie backup file</label>
        <input
          id="backup"
          type="file"
          accept=".zip,application/zip"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          required
        />
      </div>

      {problem && <Notice>{problem}</Notice>}
      <div className="actions">
        <button className="tv-button" type="submit" disabled={busy || !file}>
          <Icon name="import" />
          {busy ? "Importing" : "Import cookbook"}
        </button>
        <Link className="quiet-button" to="/recipes/import">
          Cancel
        </Link>
      </div>
    </form>
  );
}

function Result({ result }: { result: CookbookImport }) {
  return (
    <div className="recipe-form">
      <h1>Import from Mealie</h1>
      <p className="status" role="status">
        <Icon name="check" />
        {result.imported > 0
          ? `Saved ${count(result.imported)} to My recipes.`
          : "No new recipes to save."}
      </p>
      {result.already_saved > 0 && (
        <p>{count(result.already_saved)} already in your cookbook, left as they were.</p>
      )}
      {result.photos_added > 0 && <p>Added photos to {count(result.photos_added)} of those.</p>}
      {result.tags_added > 0 && <p>Added tags to {count(result.tags_added)} of those.</p>}
      {result.failed.length > 0 && (
        <section className="stack-tight">
          <Notice>We couldn’t read {count(result.failed.length)}. Enter these by hand:</Notice>
          <ul className="ingredients">
            {result.failed.map((item, index) => (
              <li key={index}>{item.title}</li>
            ))}
          </ul>
        </section>
      )}
      <div className="actions">
        <Link className="tv-button" to="/">
          <Icon name="recipes" />
          Open My recipes
        </Link>
      </div>
    </div>
  );
}
