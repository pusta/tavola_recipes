import { useCallback, useEffect, useState } from "react";

import { BrowserRouter, Route, Routes } from "react-router";

import { getCurrentUser, isSetupRequired, setSessionEndedHandler, signOut, type User } from "./api";
import { ImportScreen } from "./ImportScreen";
import { Layout, NotFound } from "./Layout";
import { MealieImportScreen } from "./MealieImportScreen";
import { Notice, UNREACHABLE } from "./Notice";
import { RecipeEditor } from "./RecipeEditor";
import { RecipeList } from "./RecipeList";
import { RecipePage } from "./RecipePage";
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
    // A session that expires mid-visit returns to the sign-in screen.
    setSessionEndedHandler(() => setStage({ name: "signed-out" }));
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
        <BrowserRouter>
          <Layout user={stage.user} onSignOut={() => void signOut().finally(load)}>
            <Routes>
              <Route path="/" element={<RecipeList />} />
              <Route path="/recipes/new" element={<RecipeEditor />} />
              <Route path="/recipes/import" element={<ImportScreen />} />
              <Route path="/recipes/import/mealie" element={<MealieImportScreen />} />
              <Route path="/recipes/:id" element={<RecipePage />} />
              <Route path="/recipes/:id/edit" element={<RecipeEditor />} />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </Layout>
        </BrowserRouter>
      );
  }
}
