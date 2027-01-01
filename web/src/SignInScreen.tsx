import { type FormEvent, useState } from "react";

import { signIn, type User } from "./api";
import { Field } from "./Field";
import { explain, Notice } from "./Notice";
import { Logo } from "./Welcome";

export function SignInScreen({ onDone }: { onDone: (user: User) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      onDone(await signIn(username, password));
    } catch (error) {
      setProblem(explain(error, { 401: "Wrong username or password." }));
      setBusy(false);
    }
  }

  return (
    <main className="welcome">
      <Logo />
      <form className="card" onSubmit={submit}>
        <h1>Sign in</h1>
        <Field
          label="Username"
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          autoComplete="username"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          required
          autoFocus
        />
        <Field
          label="Password"
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          autoComplete="current-password"
          required
        />
        {problem && <Notice>{problem}</Notice>}
        <button className="tv-button" type="submit" disabled={busy}>
          Sign in
        </button>
      </form>
    </main>
  );
}
