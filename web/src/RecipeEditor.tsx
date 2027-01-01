import { type FormEvent, useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";

import {
  ApiError,
  createRecipe,
  getRecipe,
  listTags,
  type ImportedRecipe,
  type RecipeDraft,
  removePhoto,
  updateRecipe,
  uploadPhoto,
} from "./api";
import { Field, TextArea } from "./Field";
import { Icon } from "./Icon";
import { NotFound } from "./Layout";
import { explain, Notice } from "./Notice";
import { formatLines, parseLines } from "./recipeText";
import { TagsField } from "./TagsField";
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
  if (id && loaded.data) {
    return (
      <RecipeForm
        key={id}
        id={id}
        heading={heading}
        initial={loaded.data}
        photo={loaded.data.photo?.card}
      />
    );
  }
  return (
    <RecipeForm
      heading={heading}
      initial={imported?.recipe ?? null}
      // Shown straight from the original site until the recipe is saved and a copy is kept.
      photo={imported?.recipe.photo_url ?? undefined}
      review={reviewNote(imported)}
    />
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

// The photo is either left as it came, replaced by a file from this device, or absent.
type PhotoChoice = { kind: "asis" } | { kind: "file"; file: File; preview: string } | { kind: "none" };

function toDraft(form: Form, tags: string[]): RecipeDraft {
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
    tags,
  };
}

interface RecipeFormProps {
  heading: string;
  initial: RecipeDraft | null;
  /** The saved recipe being edited. Without it, saving creates a new one. */
  id?: string;
  /** Shown above an imported draft. */
  review?: string;
  /** Where to show the photo the recipe starts with, if it has one. */
  photo?: string;
}

function RecipeForm({ heading, initial, id, review, photo }: RecipeFormProps) {
  const navigate = useNavigate();
  const [form, setForm] = useState(() => toForm(initial));
  const [tags, setTags] = useState<string[]>(initial?.tags ?? []);
  // Tags already in the cookbook, offered as suggestions. The form works without them.
  const known = useLoad(listTags, []);
  const [choice, setChoice] = useState<PhotoChoice>({ kind: photo ? "asis" : "none" });
  const preview = choice.kind === "file" ? choice.preview : choice.kind === "asis" ? photo : null;

  // Release the in-memory copy of a chosen file once it is no longer shown.
  useEffect(() => {
    if (choice.kind !== "file") return;
    return () => URL.revokeObjectURL(choice.preview);
  }, [choice]);

  function choosePhoto(file: File | undefined) {
    if (file) setChoice({ kind: "file", file, preview: URL.createObjectURL(file) });
  }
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
      const draft = toDraft(form, tags);
      // An imported draft's photo is fetched by the server as part of saving.
      if (!id && choice.kind === "asis") draft.photo_url = initial?.photo_url ?? null;
      const saved = id ? await updateRecipe(id, draft) : await createRecipe(draft);
      // The recipe is saved by now, so a photo problem is reported on its page, not here.
      let photoFailed = false;
      try {
        if (choice.kind === "file") await uploadPhoto(saved.id, choice.file);
        else if (choice.kind === "none" && saved.photo) await removePhoto(saved.id);
      } catch {
        photoFailed = choice.kind === "file";
      }
      navigate(`/recipes/${saved.id}`, { replace: true, state: { saved: true, photoFailed } });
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
        <legend>Photo</legend>
        {preview && (
          <img className="photo-preview" src={preview} alt="" referrerPolicy="no-referrer" />
        )}
        <div className="actions photo-actions">
          <label className="quiet-button">
            {preview ? "Choose another photo" : "Choose a photo"}
            <input
              className="visually-hidden"
              type="file"
              accept="image/jpeg,image/png,image/webp,image/gif"
              onChange={(event) => {
                choosePhoto(event.target.files?.[0]);
                event.target.value = "";
              }}
            />
          </label>
          {preview && (
            <button className="quiet-button" type="button" onClick={() => setChoice({ kind: "none" })}>
              <Icon name="trash" />
              Remove photo
            </button>
          )}
        </div>
      </fieldset>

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

      <TagsField
        value={tags}
        onChange={setTags}
        suggestions={known.status === "ready" ? known.data.map((tag) => tag.name) : []}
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
