import React from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "react-router-dom";
import "./styles.css";
import { detectWorkspaceSurface, mountSpecialSurface } from "./special-surfaces.js";
import { AuthProvider } from "./shared/auth/AuthContext";
import { ToastProvider } from "./shared/ui/ToastProvider";
import { router } from "./app/router";

const app = document.querySelector("#app");

if (!app) {
  throw new Error("Cart Titan app root was not found");
}

const specialSurface = detectWorkspaceSurface(window.location.hostname, window.location.pathname);

if (specialSurface) {
  mountSpecialSurface({ app, surface: specialSurface });
} else {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        refetchOnWindowFocus: false,
        retry: 1,
        staleTime: 30_000,
      },
    },
  });

  createRoot(app).render(
    <React.StrictMode>
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <AuthProvider>
            <RouterProvider router={router} />
          </AuthProvider>
        </ToastProvider>
      </QueryClientProvider>
    </React.StrictMode>,
  );
}
