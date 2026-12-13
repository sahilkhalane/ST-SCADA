import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "sonner";
import "@fontsource-variable/inter";
import "@fontsource/ibm-plex-mono/500.css";
import "./styles/main.css";
import "./styles/access.css";
import { client } from "./services/api";
import { App } from "./layouts/App";
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <BrowserRouter>
      <App />
      <Toaster theme="system" position="top-right" closeButton />
    </BrowserRouter>
  </QueryClientProvider>,
);
