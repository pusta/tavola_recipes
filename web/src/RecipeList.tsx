import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { listRecipes, listTags, type RecipeSummary } from "./api";
import { Icon } from "./Icon";
import { explain, Notice } from "./Notice";
import { formatMinutes, siteName } from "./recipeText";
import { useLoad, useTitle } from "./useLoad";

const PAGE_SIZE = 60;
// How long to wait after the last keystroke before searching.
const TYPING_PAUSE_MS = 300;

export function RecipeList() {
  useTitle("My recipes");
  // The search lives in the address, so it survives a reload and can be bookmarked or shared.
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const tags = params.getAll("tag");
  const filterKey = params.toString();
  const filtering = q !== "" || tags.length > 0;

  const first = useLoad(() => listRecipes(0, PAGE_SIZE, { q, tags }), [filterKey]);
  const allTags = useLoad(listTags, []);
  // Later pages belong to the search they were loaded for.
  const [more, setMore] = useState<{ key: string; items: RecipeSummary[] }>({ key: "", items: [] });
  const [loadingMore, setLoadingMore] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [showTags, setShowTags] = useState(tags.length > 0);

  const extra = more.key === filterKey ? more.items : [];
  const recipes = first.status === "ready" ? [...first.data.items, ...extra] : [];
  const total = first.status === "ready" ? first.data.total : 0;

  function setFilter(next: { q?: string; tags?: string[] }) {
    const updated = new URLSearchParams();
    const nextQ = next.q ?? q;
    if (nextQ) updated.set("q", nextQ);
    for (const tag of next.tags ?? tags) updated.append("tag", tag);
    setParams(updated, { replace: true });
  }

  function toggleTag(name: string) {
    setFilter({ tags: tags.includes(name) ? tags.filter((t) => t !== name) : [...tags, name] });
  }

  // The box holds what is being typed; the search follows once typing pauses.
  const [typed, setTyped] = useState(q);
  useEffect(() => setTyped(q), [q]);
  useEffect(() => {
    if (typed.trim() === q) return;
    const timer = setTimeout(() => setFilter({ q: typed.trim() }), TYPING_PAUSE_MS);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [typed]);

  async function showMore() {
    setLoadingMore(true);
    setProblem(null);
    try {
      const page = await listRecipes(recipes.length, PAGE_SIZE, { q, tags });
      setMore({ key: filterKey, items: [...extra, ...page.items] });
    } catch (error) {
      setProblem(explain(error));
    } finally {
      setLoadingMore(false);
    }
  }

  const tagList = allTags.status === "ready" ? allTags.data : [];

  return (
    <div className="stack">
      <div className="title-row">
        <h1>My recipes</h1>
        <div className="actions">
          <Link className="tv-button" to="/recipes/import">
            <Icon name="import" />
            Import from link
          </Link>
          <Link className="quiet-button" to="/recipes/new">
            <Icon name="add" />
            Write a recipe
          </Link>
        </div>
      </div>

      <div className="stack-tight">
        <div className="search-row">
          <div className="search-field">
            <Icon name="search" />
            <input
              type="search"
              aria-label="Search cookbook"
              placeholder="Search cookbook"
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
              enterKeyHint="search"
              maxLength={200}
            />
          </div>
          {tagList.length > 0 && (
            <button
              className="quiet-button"
              type="button"
              aria-expanded={showTags}
              aria-controls="tag-filters"
              onClick={() => setShowTags(!showTags)}
            >
              <Icon name="filter" />
              {tags.length > 0 ? `Tags (${tags.length})` : "Tags"}
            </button>
          )}
        </div>

        {showTags && tagList.length > 0 && (
          <ul className="chips" id="tag-filters" aria-label="Filter by tag">
            {tagList.map((tag) => {
              const selected = tags.includes(tag.name);
              return (
                <li key={tag.name}>
                  <button
                    className="chip"
                    type="button"
                    aria-pressed={selected}
                    onClick={() => toggleTag(tag.name)}
                  >
                    {/* Selected shows a check as well as the color change. */}
                    {selected && <Icon name="check" />}
                    {tag.name}
                    <span className="chip-count">{tag.recipes}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}

        {filtering && first.status === "ready" && (
          <p className="muted filter-summary" role="status">
            {total === 0
              ? "No recipes match."
              : total === 1
                ? "1 recipe matches."
                : `${total} recipes match.`}{" "}
            <button className="link-button" type="button" onClick={() => setParams({}, { replace: true })}>
              Clear search
            </button>
          </p>
        )}
      </div>

      {first.status === "failed" && <Notice>{explain(first.error)}</Notice>}
      {first.status === "ready" && total === 0 && !filtering && (
        <p className="empty">Save your first recipe from a link or write one here.</p>
      )}

      <ul className="recipe-grid">
        {recipes.map((recipe) => (
          <li key={recipe.id}>
            <RecipeCard recipe={recipe} />
          </li>
        ))}
      </ul>

      {problem && <Notice>{problem}</Notice>}
      {recipes.length < total && (
        <button className="quiet-button" type="button" onClick={showMore} disabled={loadingMore}>
          Show more
        </button>
      )}
    </div>
  );
}

function RecipeCard({ recipe }: { recipe: RecipeSummary }) {
  const credit = recipe.author ?? (recipe.source_url ? siteName(recipe.source_url) : null);
  return (
    <Link className="recipe-card" to={`/recipes/${recipe.id}`}>
      {recipe.photo && (
        <img className="recipe-card-photo" src={recipe.photo.card} alt="" loading="lazy" />
      )}
      <h2>{recipe.title}</h2>
      {recipe.description && <p className="recipe-card-note">{recipe.description}</p>}
      {(credit || recipe.total_minutes != null) && (
        <p className="meta">
          {recipe.total_minutes != null && (
            <span className="meta-item">
              <Icon name="timer" />
              {formatMinutes(recipe.total_minutes)}
            </span>
          )}
          {credit && <span>{credit}</span>}
        </p>
      )}
    </Link>
  );
}
