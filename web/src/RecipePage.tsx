import { useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";

import { ApiError, deleteRecipe, getRecipe, type Recipe } from "./api";
import { Icon } from "./Icon";
import { NotFound } from "./Layout";
import { explain, Notice } from "./Notice";
import { formatMinutes, groupLines, siteName } from "./recipeText";
import { useLoad, useTitle } from "./useLoad";

export function RecipePage() {
  const { id = "" } = useParams();
  const loaded = useLoad(() => getRecipe(id), [id]);
  const state = useLocation().state as { saved?: boolean; photoFailed?: boolean } | null;
  useTitle(loaded.status === "ready" ? loaded.data.title : undefined);

  if (loaded.status === "loading") return null;
  if (loaded.status === "failed") {
    // A malformed ID (422) is as much "not here" as an unknown one.
    const missing = loaded.error instanceof ApiError && [404, 422].includes(loaded.error.status);
    return missing ? <NotFound /> : <Notice>{explain(loaded.error)}</Notice>;
  }
  return (
    <RecipeView
      recipe={loaded.data}
      justSaved={state?.saved === true}
      photoFailed={state?.photoFailed === true}
    />
  );
}

interface RecipeViewProps {
  recipe: Recipe;
  justSaved: boolean;
  /** The recipe was saved, but the photo chosen with it was not. */
  photoFailed: boolean;
}

function RecipeView({ recipe, justSaved, photoFailed }: RecipeViewProps) {
  const facts: [string, string][] = [];
  if (recipe.recipe_yield) facts.push(["Yield", recipe.recipe_yield]);
  else if (recipe.servings != null) facts.push(["Serves", String(recipe.servings)]);
  if (recipe.prep_minutes != null) facts.push(["Prep", formatMinutes(recipe.prep_minutes)]);
  if (recipe.cook_minutes != null) facts.push(["Cook", formatMinutes(recipe.cook_minutes)]);
  if (recipe.total_minutes != null) facts.push(["Total", formatMinutes(recipe.total_minutes)]);

  return (
    <article className="recipe">
      {justSaved && (
        <p className="status" role="status">
          <Icon name="check" />
          Saved to My recipes.
        </p>
      )}
      {photoFailed && (
        <Notice>
          We couldn’t use that photo. Edit the recipe and choose a JPEG, PNG, WebP or GIF under 20
          MB.
        </Notice>
      )}

      <header className="stack-tight">
        <h1>{recipe.title}</h1>
        {(recipe.author || recipe.source_url) && (
          <p className="meta">
            {recipe.author && <span>By {recipe.author}</span>}
            {recipe.source_url && (
              <a className="meta-item" href={recipe.source_url} target="_blank" rel="noreferrer">
                <Icon name="link" />
                {siteName(recipe.source_url)}
              </a>
            )}
          </p>
        )}
      </header>

      {recipe.photo && (
        <a
          className="recipe-photo-link"
          href={recipe.photo.full}
          target="_blank"
          rel="noreferrer"
          aria-label={`Open the whole photo of ${recipe.title}`}
        >
          <img className="recipe-photo" src={recipe.photo.full} alt={recipe.title} />
        </a>
      )}

      {recipe.description && <p className="recipe-note">{recipe.description}</p>}

      {facts.length > 0 && (
        <dl className="facts">
          {facts.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      )}

      {recipe.tags.length > 0 && (
        <ul className="chips" aria-label="Tags">
          {recipe.tags.map((tag) => (
            <li key={tag}>
              <Link className="chip" to={`/?tag=${encodeURIComponent(tag)}`}>
                <Icon name="tag" />
                {tag}
              </Link>
            </li>
          ))}
        </ul>
      )}

      {recipe.ingredients.length > 0 && (
        <section className="stack-tight">
          <h2>Ingredients</h2>
          {groupLines(recipe.ingredients).map((group) => (
            <div key={group.offset} className="stack-tight">
              {group.section && <h3>{group.section}</h3>}
              <ul className="ingredients">
                {group.lines.map((text, index) => (
                  <li key={index}>{text}</li>
                ))}
              </ul>
            </div>
          ))}
        </section>
      )}

      {recipe.steps.length > 0 && (
        <section className="stack-tight">
          <h2>Steps</h2>
          {groupLines(recipe.steps).map((group) => (
            <div key={group.offset} className="stack-tight">
              {group.section && <h3>{group.section}</h3>}
              <ol className="steps" start={group.offset + 1}>
                {group.lines.map((text, index) => (
                  <li key={index}>{text}</li>
                ))}
              </ol>
            </div>
          ))}
        </section>
      )}

      <RecipeActions recipe={recipe} />
    </article>
  );
}

function RecipeActions({ recipe }: { recipe: Recipe }) {
  const navigate = useNavigate();
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function remove() {
    setBusy(true);
    setProblem(null);
    try {
      await deleteRecipe(recipe.id);
      navigate("/", { replace: true });
    } catch (error) {
      setProblem(explain(error));
      setBusy(false);
    }
  }

  return (
    <footer className="actions">
      <Link className="quiet-button" to={`/recipes/${recipe.id}/edit`}>
        <Icon name="edit" />
        Edit
      </Link>
      <button className="quiet-button" type="button" onClick={() => dialog.current?.showModal()}>
        <Icon name="trash" />
        Delete
      </button>

      <dialog ref={dialog} className="dialog" aria-labelledby="delete-title">
        <h2 id="delete-title">Delete this recipe?</h2>
        <p>“{recipe.title}” will be removed from your cookbook for everyone. You can’t undo this.</p>
        {problem && <Notice>{problem}</Notice>}
        <div className="actions">
          <button className="tv-button" type="button" onClick={remove} disabled={busy}>
            <Icon name="trash" />
            Delete recipe
          </button>
          <button className="quiet-button" type="button" onClick={() => dialog.current?.close()}>
            Keep it
          </button>
        </div>
      </dialog>
    </footer>
  );
}
