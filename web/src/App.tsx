import { useEffect, useState } from "react";

import { getHealth } from "./api";
import { Icon } from "./Icon";

type Connection =
  | { state: "checking" }
  | { state: "connected"; version: string }
  | { state: "failed" };

export function App() {
  const [connection, setConnection] = useState<Connection>({ state: "checking" });

  useEffect(() => {
    const controller = new AbortController();
    getHealth(controller.signal)
      .then((health) => setConnection({ state: "connected", version: health.version }))
      .catch(() => {
        if (!controller.signal.aborted) setConnection({ state: "failed" });
      });
    return () => controller.abort();
  }, []);

  return (
    <main className="welcome">
      <img className="day" src="/brand/logo.svg" width="220" alt="Tavola" />
      <img className="night" src="/brand/logo-reverse.svg" width="220" alt="Tavola" />
      <p className="tagline">Everything worth bringing to the table.</p>
      <p className="status" role="status">
        {connection.state === "connected" && (
          <>
            <Icon name="check" />
            Your cookbook is ready. Version {connection.version}
          </>
        )}
        {connection.state === "failed" && (
          <>
            <Icon name="close" />
            We couldn’t reach your cookbook. Check that the server is running.
          </>
        )}
      </p>
    </main>
  );
}
