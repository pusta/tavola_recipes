import { useState } from "react";
import { Link } from "react-router";

import { listRecipes, type RecipeSummary } from "./api";
import { Icon } from "./Icon";
import { explain, Notice } from "./Notice";
import { formatMinutes, siteName } from "./recipeText";
import { useLoad, useTitle } from "./useLoad";

const PAGE_SIZE = 60;

export function RecipeList() {
  useTitle("My recipes");
  const first = useLoad(() => listRecipes(0, PAGE_SIZE), []);
  const [more, setMore] = useState<RecipeSummary[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const recipes = first.status === "ready" ? [...first.data.items, ...more] : [];
  const total = first.status === "ready" ? first.data.total : 0;

  async function showMore() {
    setLoadingMore(true);
    setProblem(null);
    try {
      const page = await listRecipes(recipes.length, PAGE_SIZE);
      setMore((loaded) => [...loaded, ...page.items]);
    } catch (error) {
      setProblem(explain(error));
    } finally {
      setLoadingMore(false);
    }
  }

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

      {first.status === "failed" && <Notice>{explain(first.error)}</Notice>}
      {first.status === "ready" && total === 0 && (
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
      {recipe.photo && <img className="recipe-card-photo" src={recipe.photo.card} alt="" loading="lazy" />}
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
