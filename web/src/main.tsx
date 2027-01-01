import "@fontsource/fraunces/700.css";
import "./styles/tavola.css";
import "./styles/app.css";
import "./theme";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
