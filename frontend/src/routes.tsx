import { lazy, Suspense } from "react";
import { createBrowserRouter } from "react-router-dom";
import type { RouteObject } from "react-router-dom";
import AppLayout from "./components/AppLayout";
import Spinner from "./components/Spinner";
import NotFoundPage from "./pages/NotFoundPage";
import ScanPage from "./pages/ScanPage";

const ReportPage = lazy(() => import("./pages/ReportPage"));
const HistoryPage = lazy(() => import("./pages/HistoryPage"));
const RewritePage = lazy(() => import("./pages/RewritePage"));
const RewriteStartPage = lazy(() => import("./pages/RewriteStartPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));

const lazyEl = (el: JSX.Element) => <Suspense fallback={<Spinner />}>{el}</Suspense>;

export const routes: RouteObject[] = [
  {
    element: <AppLayout />,
    children: [
      { path: "/", element: <ScanPage /> },
      { path: "/scans/:id", element: lazyEl(<ReportPage />) },
      { path: "/scans/:id/rewrite", element: lazyEl(<RewriteStartPage />) },
      { path: "/rewrites/:rid", element: lazyEl(<RewritePage />) },
      { path: "/history", element: lazyEl(<HistoryPage />) },
      { path: "/settings", element: lazyEl(<SettingsPage />) },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];

export const router = createBrowserRouter(routes);
