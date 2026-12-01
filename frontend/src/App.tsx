import { lazy, Suspense } from "react";
import { createBrowserRouter, Navigate, RouterProvider } from "react-router";
import { AppShell } from "@/components/layout/AppShell";
import MarchesLayout from "@/marches/MarchesLayout";
import { ErrorBoundary } from "@/marches/components/ErrorBoundary";
import { Skeleton } from "@/components/ui/skeleton";

const Cockpit = lazy(() => import("@/marches/pages/Cockpit"));
const MarcheDetail = lazy(() => import("@/marches/pages/MarcheDetail"));
const Passation = lazy(() => import("@/marches/pages/Passation"));
const Execution = lazy(() => import("@/marches/pages/Execution"));
const Assistant = lazy(() => import("@/marches/pages/Assistant"));
const Audit = lazy(() => import("@/marches/pages/Audit"));
const Documents = lazy(() => import("@/marches/pages/Documents"));
const Planning = lazy(() => import("@/marches/pages/Planning"));
const Securite = lazy(() => import("@/marches/pages/Securite"));
const ProjetAValider = lazy(() => import("@/marches/pages/ProjetAValider"));

const fallback = (
  <div className="space-y-4 py-6">
    <Skeleton className="h-8 w-64" />
    <Skeleton className="h-28 w-full" />
    <Skeleton className="h-64 w-full" />
  </div>
);
const s = (el: React.ReactNode) => <Suspense fallback={fallback}>{el}</Suspense>;

const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <Navigate to="/pilot" replace /> },
      {
        element: <MarchesLayout />,
        children: [
          {
            path: "pilot",
            children: [
              { index: true, element: s(<Cockpit />) },
              { path: "marche", element: s(<MarcheDetail />) },
              { path: "passation", element: s(<Passation />) },
              { path: "execution", element: s(<Execution />) },
              { path: "assistant", element: s(<Assistant />) },
              { path: "documents", element: s(<Documents />) },
              { path: "audit", element: s(<Audit />) },
            ],
          },
          { path: "planning", element: s(<Planning />) },
          { path: "securite", element: s(<Securite />) },
        ],
      },
      { path: "*", element: <Navigate to="/pilot" replace /> },
    ],
  },
  /* Printable « PROJET À VALIDER » page: outside the app shell so it prints clean */
  { path: "/projet/:id", element: <ErrorBoundary>{s(<ProjetAValider />)}</ErrorBoundary> },
]);

export default function App() {
  return <RouterProvider router={router} />;
}
