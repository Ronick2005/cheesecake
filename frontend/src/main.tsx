import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router/dom";
import { queryClient } from "./api/queries";
import { Toasts } from "./components/Toasts";
import { router } from "./router";
import { ConfirmCode } from "./session/ConfirmCode";
import { signedIn } from "./session/keys";
import "./styles/index.css";

signedIn.subscribe(() => queryClient.clear());

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root");
createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
      <ConfirmCode />
      <Toasts />
    </QueryClientProvider>
  </StrictMode>,
);
