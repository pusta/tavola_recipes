import type { ReactNode } from "react";
import { Link } from "react-router";

import type { User } from "./api";
import { useTitle } from "./useLoad";
import { Logo } from "./Welcome";

interface LayoutProps {
  user: User;
  onSignOut: () => void;
  children: ReactNode;
}

export function Layout({ user, onSignOut, children }: LayoutProps) {
  return (
    <>
      <header className="masthead">
        <Link to="/" className="masthead-logo" aria-label="Tavola, my recipes">
          <Logo width={132} />
        </Link>
        <span className="muted masthead-user">{user.display_name}</span>
        <button className="quiet-button" type="button" onClick={onSignOut}>
          Sign out
        </button>
      </header>
      <main className="page">{children}</main>
    </>
  );
}

export function NotFound() {
  useTitle("Not found");
  return (
    <div className="stack">
      <h1>We couldn’t find that page</h1>
      <p>
        <Link to="/">Back to My recipes</Link>
      </p>
    </div>
  );
}
