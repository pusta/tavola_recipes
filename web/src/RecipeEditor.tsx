import { type FormEvent, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";

import {
  ApiError,
  createRecipe,
  getRecipe,
  type ImportedRecipe,
  type RecipeDraft,
  updateRecipe,
} from "./api";
import { Field, TextArea } from "./Field";
import { Icon } from "./Icon";
import { NotFound } from "./Layout";
import { explain, Notice } from "./Notice";
import { formatLines, parseLines } from "./recipeText";
import { useLoad, useTitle } from "./useLoad";

/**
 * Writes a new recipe at /recipes/new, or edits the one named in the address.
 * A new recipe may start from a draft handed over by the import screen.
 */
export function RecipeEditor() {
  const { id } = useParams();
  const imported = (useLocation().state as { imported?: ImportedRecipe } | null)?.imported;
  const loaded = useLoad(() => (id ? getRecipe(id) : Promise.resolve(null)), [id]);
  const heading = id ? "Edit recipe" : imported ? "Review recipe" : "Write a recipe";
  useTitle(heading);

  if (loaded.status === "loading") return null;
  if (loaded.status === "failed") {
    const missing = loaded.error instanceof ApiError && [404, 422].includes(loaded.error.status);
    return missing ? <NotFound /> : <Notice>{explain(loaded.error)}</Notice>;
  }
  if (id) return <RecipeForm key={id} id={id} heading={heading} initial={loaded.data} />;
  return (
    <RecipeForm heading={heading} initial={imported?.recipe ?? null} review={reviewNote(imported)} />
  );
}

function reviewNote(imported: ImportedRecipe | undefined): string | undefined {
  if (!imported) return undefined;
  if (imported.missing.includes("steps")) {
    return "We found the ingredients. Add the missing steps below.";
  }
  if (imported.missing.includes("ingredients")) {
    return "We found the steps. Add the missing ingredients below.";
  }
  return "Check the ingredients and steps before saving.";
}

// Every field is held as the text in its box, and converted when saving.
function toForm(recipe: RecipeDraft | null) {
  const number = (value: number | null | undefined) => (value == null ? "" : String(value));
  return {
    title: recipe?.title ?? "",
    description: recipe?.description ?? "",
    source_url: recipe?.source_url ?? "",
    author: recipe?.author ?? "",
    recipe_yield: recipe?.recipe_yield ?? "",
    servings: number(recipe?.servings),
    prep_minutes: number(recipe?.prep_minutes),
    cook_minutes: number(recipe?.cook_minutes),
    total_minutes: number(recipe?.total_minutes),
    ingredients: formatLines(recipe?.ingredients ?? []),
    steps: formatLines(recipe?.steps ?? []),
  };
}

type Form = ReturnType<typeof toForm>;

function toDraft(form: Form): RecipeDraft {
  const text = (value: string) => value.trim() || null;
  // Blank means unknown, which is kept blank rather than saved as zero.
  const number = (value: string) => (value.trim() === "" ? null : Number(value));
  return {
    title: form.title.trim(),
    description: text(form.description),
    source_url: text(form.source_url),
    author: text(form.author),
    recipe_yield: text(form.recipe_yield),
    servings: number(form.servings),
    prep_minutes: number(form.prep_minutes),
    cook_minutes: number(form.cook_minutes),
    total_minutes: number(form.total_minutes),
    ingredients: parseLines(form.ingredients),
    steps: parseLines(form.steps),
  };
}

interface RecipeFormProps {
  heading: string;
  initial: RecipeDraft | null;
  /** The saved recipe being edited. Without it, saving creates a new one. */
  id?: string;
  /** Shown above an imported draft. */
  review?: string;
}

function RecipeForm({ heading, initial, id, review }: RecipeFormProps) {
  const navigate = useNavigate();
  const [form, setForm] = useState(() => toForm(initial));
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const bind = (name: keyof Form) => ({
    value: form[name],
    onChange: (event: { target: { value: string } }) =>
      setForm((current) => ({ ...current, [name]: event.target.value })),
  });

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      const draft = toDraft(form);
      const saved = id ? await updateRecipe(id, draft) : await createRecipe(draft);
      navigate(`/recipes/${saved.id}`, { replace: true, state: { saved: true } });
    } catch (error) {
      setProblem(
        explain(error, {
          404: "This recipe was deleted while you were editing it.",
          422: "Check the details and try again. Links need to start with http:// or https://.",
        }),
      );
      setBusy(false);
    }
  }

  const minutes = { type: "number", inputMode: "numeric", min: 0, max: 10080 } as const;

  return (
    <form className="recipe-form" onSubmit={submit}>
      <h1>{heading}</h1>
      {review && (
        <p className="status" role="status">
          <Icon name="import" />
          {review}
        </p>
      )}

      <Field label="Title" {...bind("title")} maxLength={200} required autoFocus={!initial} />
      <TextArea
        label="Note"
        hint="A short introduction, shown under the title."
        rows={3}
        {...bind("description")}
      />

      <fieldset className="field-row">
        <legend>Yield and time</legend>
        <Field
          label="Yield"
          hint="As you’d write it, like “Makes 24 cookies”."
          {...bind("recipe_yield")}
          maxLength={200}
        />
        <Field
          label="Servings"
          type="number"
          inputMode="numeric"
          min={1}
          max={1000}
          {...bind("servings")}
        />
        <Field label="Prep minutes" {...minutes} {...bind("prep_minutes")} />
        <Field label="Cook minutes" {...minutes} {...bind("cook_minutes")} />
        <Field label="Total minutes" {...minutes} {...bind("total_minutes")} />
      </fieldset>

      <TextArea
        label="Ingredients"
        hint="One per line. End a line with a colon to make it a heading, like “For the sauce:”."
        rows={10}
        {...bind("ingredients")}
      />
      <TextArea
        label="Steps"
        hint="One per line. Headings work the same way."
        rows={12}
        {...bind("steps")}
      />

      <fieldset className="field-row">
        <legend>Source</legend>
        <Field label="Author" {...bind("author")} maxLength={200} />
        <Field
          label="Link"
          type="url"
          placeholder="https://"
          {...bind("source_url")}
          maxLength={2000}
        />
      </fieldset>

      {problem && <Notice>{problem}</Notice>}
      <div className="actions">
        <button className="tv-button" type="submit" disabled={busy}>
          Save recipe
        </button>
        <Link className="quiet-button" to={id ? `/recipes/${id}` : "/"}>
          Cancel
        </Link>
      </div>
    </form>
  );
}
