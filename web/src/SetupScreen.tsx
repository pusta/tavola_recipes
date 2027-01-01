import { type FormEvent, useState } from "react";

import { ApiError, setUp, type User } from "./api";
import { Field } from "./Field";
import { explain, Notice } from "./Notice";
import { Logo } from "./Welcome";

interface SetupScreenProps {
  onDone: (user: User) => void;
  /** Someone else finished setup first, so this screen no longer applies. */
  onAlreadySetUp: () => void;
}

export function SetupScreen({ onDone, onAlreadySetUp }: SetupScreenProps) {
  const [displayName, setDisplayName] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      onDone(await setUp({ display_name: displayName, username, password }));
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) return onAlreadySetUp();
      setProblem(explain(error, { 422: "Check the username and password, then try again." }));
      setBusy(false);
    }
  }

  return (
    <main className="welcome">
      <Logo />
      <p className="tagline">Everything worth bringing to the table.</p>
      <form className="card" onSubmit={submit}>
        <h1>Create your account</h1>
        <p className="muted">
          This first account manages the household. You can add other people later.
        </p>
        <Field
          label="Your name"
          value={displayName}
          onChange={(event) => setDisplayName(event.target.value)}
          autoComplete="name"
          maxLength={200}
          required
          autoFocus
        />
        <Field
          label="Username"
          hint="Letters, numbers, dots, dashes and underscores."
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          autoComplete="username"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          pattern="[A-Za-z0-9._\-]+"
          maxLength={50}
          required
        />
        <Field
          label="Password"
          hint="At least 8 characters."
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          autoComplete="new-password"
          minLength={8}
          maxLength={200}
          required
        />
        {problem && <Notice>{problem}</Notice>}
        <button className="tv-button" type="submit" disabled={busy}>
          Create account
        </button>
      </form>
    </main>
  );
}
