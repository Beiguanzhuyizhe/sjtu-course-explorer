import { createRoot } from "react-dom/client";
import { APIErrorBoundary } from "./components/Boundary";
import { App } from "./app/App";
import "./styles/base.css";
import "./styles/pages.css";
import "./styles/responsive.css";

createRoot(document.getElementById("root")!).render(
  <APIErrorBoundary>
    <App />
  </APIErrorBoundary>,
);
