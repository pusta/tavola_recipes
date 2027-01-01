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
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  // The session travels in a cookie the browser attaches by itself.
  const response = await fetch(`/api/v1${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const detail = await response
      .json()
      .then((data) => data?.detail)
      .catch(() => undefined);
    throw new ApiError(response.status, typeof detail === "string" ? detail : response.statusText);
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
