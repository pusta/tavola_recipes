import { useCallback, useEffect, useState } from "react";

import { getCurrentUser, isSetupRequired, signOut, type User } from "./api";
import { Notice, UNREACHABLE } from "./Notice";
import { SetupScreen } from "./SetupScreen";
import { SignInScreen } from "./SignInScreen";
import { Welcome } from "./Welcome";

type Stage =
  | { name: "loading" }
  | { name: "unreachable" }
  | { name: "setup" }
  | { name: "signed-out" }
  | { name: "signed-in"; user: User };

export function App() {
  const [stage, setStage] = useState<Stage>({ name: "loading" });

  const load = useCallback(async () => {
    try {
      const user = await getCurrentUser();
      if (user) setStage({ name: "signed-in", user });
      else if (await isSetupRequired()) setStage({ name: "setup" });
      else setStage({ name: "signed-out" });
    } catch {
      setStage({ name: "unreachable" });
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const signedIn = (user: User) => setStage({ name: "signed-in", user });

  switch (stage.name) {
    case "loading":
      return <Welcome />;
    case "unreachable":
      return (
        <Welcome>
          <Notice>{UNREACHABLE}</Notice>
          <button className="tv-button" type="button" onClick={() => void load()}>
            Try again
          </button>
        </Welcome>
      );
    case "setup":
      return <SetupScreen onDone={signedIn} onAlreadySetUp={() => void load()} />;
    case "signed-out":
      return <SignInScreen onDone={signedIn} />;
    case "signed-in":
      return (
        <Welcome>
          <p className="muted">Signed in as {stage.user.display_name}</p>
          <button
            className="quiet-button"
            type="button"
            onClick={() => void signOut().finally(load)}
          >
            Sign out
          </button>
        </Welcome>
      );
  }
}
