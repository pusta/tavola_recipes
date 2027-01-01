export interface User {
  id: string;
  username: string;
  display_name: string;
  is_admin: boolean;
}

export interface NewAccount {
  username: string;
  display_name: string;
  password: string;
}

/** The server answered, but refused the request. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    /** Whatever the server sent to explain itself. */
    readonly body?: unknown,
  ) {
    super(message);
  }
}

let onSessionEnded: () => void = () => {};

/** Called when the server stops recognizing the session, so the app can ask to sign in again. */
export function setSessionEndedHandler(handler: () => void) {
  onSessionEnded = handler;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  // A file goes as a form upload; anything else as JSON.
  const isUpload = body instanceof FormData;
  // The session travels in a cookie the browser attaches by itself.
  const response = await fetch(`/api/v1${path}`, {
    method,
    headers: body === undefined || isUpload ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : isUpload ? body : JSON.stringify(body),
  });
  if (response.status === 401 && path !== "/session") onSessionEnded();
  if (!response.ok) {
    const data: unknown = await response.json().catch(() => undefined);
    const detail = (data as { detail?: unknown } | undefined)?.detail;
    throw new ApiError(
      response.status,
      typeof detail === "string" ? detail : response.statusText,
      data,
    );
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

export async function isSetupRequired(): Promise<boolean> {
  return (await request<{ required: boolean }>("GET", "/setup")).required;
}

export async function setUp(account: NewAccount): Promise<User> {
  return (await request<{ user: User }>("POST", "/setup", account)).user;
}

/** The signed-in user, or null when nobody is signed in. */
export async function getCurrentUser(): Promise<User | null> {
  try {
    return (await request<{ user: User }>("GET", "/session")).user;
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

export async function signIn(username: string, password: string): Promise<User> {
  return (await request<{ user: User }>("POST", "/session", { username, password })).user;
}

export async function signOut(): Promise<void> {
  await request<void>("DELETE", "/session");
}

/** An ingredient or a step, optionally under a heading such as "For the sauce". */
export interface Line {
  section: string | null;
  text: string;
}

export interface RecipeSummary {
  id: string;
  title: string;
  description: string | null;
  source_url: string | null;
  author: string | null;
  total_minutes: number | null;
  /** In alphabetical order. */
  tags: string[];
  /** Addresses on this server: a 4:3 crop for cards and the whole picture. */
  photo: { card: string; full: string } | null;
  created_at: string;
  updated_at: string;
}

export interface Recipe extends RecipeSummary {
  recipe_yield: string | null;
  servings: number | null;
  prep_minutes: number | null;
  cook_minutes: number | null;
  ingredients: Line[];
  steps: Line[];
}

export type RecipeDraft = Omit<Recipe, "id" | "created_at" | "updated_at" | "photo"> & {
  /** A picture on the web for the server to download and keep as the recipe's photo. */
  photo_url?: string | null;
};

export interface RecipePage {
  items: RecipeSummary[];
  total: number;
}

export interface RecipeFilter {
  /** Words to look for in titles, descriptions, authors, sites, ingredients and tags. */
  q: string;
  /** A recipe must carry every one of these. */
  tags: string[];
}

export function listRecipes(
  offset: number,
  limit: number,
  filter?: RecipeFilter,
): Promise<RecipePage> {
  const params = new URLSearchParams({ offset: String(offset), limit: String(limit) });
  if (filter?.q) params.set("q", filter.q);
  for (const tag of filter?.tags ?? []) params.append("tag", tag);
  return request("GET", `/recipes?${params}`);
}

export interface TagCount {
  name: string;
  /** How many recipes carry the tag. */
  recipes: number;
}

export function listTags(): Promise<TagCount[]> {
  return request("GET", "/tags");
}

export function getRecipe(id: string): Promise<Recipe> {
  return request("GET", `/recipes/${encodeURIComponent(id)}`);
}

export function createRecipe(draft: RecipeDraft): Promise<Recipe> {
  return request("POST", "/recipes", draft);
}

export function updateRecipe(id: string, draft: RecipeDraft): Promise<Recipe> {
  return request("PUT", `/recipes/${encodeURIComponent(id)}`, draft);
}

export function uploadPhoto(id: string, file: File): Promise<Recipe> {
  const form = new FormData();
  form.append("file", file);
  return request("PUT", `/recipes/${encodeURIComponent(id)}/photo`, form);
}

export function removePhoto(id: string): Promise<Recipe> {
  return request("DELETE", `/recipes/${encodeURIComponent(id)}/photo`);
}

export function deleteRecipe(id: string): Promise<void> {
  return request("DELETE", `/recipes/${encodeURIComponent(id)}`);
}

export interface ImportedRecipe {
  /** A draft to review. It isn't saved until the cook saves it. */
  recipe: RecipeDraft;
  missing: ("ingredients" | "steps")[];
}

/** Why an import was refused, when the server gave a reason. */
export interface ImportProblem {
  code: "duplicate" | "unreachable" | "not_a_recipe";
  recipe_id: string | null;
}

export function importRecipe(url: string): Promise<ImportedRecipe> {
  return request("POST", "/imports", { url });
}

export interface CookbookImport {
  imported: number;
  already_saved: number;
  photos_added: number;
  tags_added: number;
  failed: { title: string; reason: string }[];
}

/** Adds the recipes from a Mealie backup (.zip) to the cookbook. */
export function importMealieBackup(file: File): Promise<CookbookImport> {
  const form = new FormData();
  form.append("file", file);
  return request("POST", "/imports/mealie", form);
}
