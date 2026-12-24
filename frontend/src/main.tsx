import "@fontsource-variable/anek-devanagari/wght.css";
import "@fontsource-variable/anek-kannada/wght.css";
import "@fontsource-variable/anek-latin/wght.css";
import "@fontsource/rozha-one/latin.css";
import { MotionConfig } from "framer-motion";
import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router-dom";
import { StoreProvider } from "./lib/store";
import Home from "./pages/Home";
import "./styles.css";
import { Shell } from "./ui/Shell";

const page = (load: () => Promise<{ default: React.ComponentType }>) => {
  const Page = lazy(load);
  return <Suspense fallback={<div className="wrap py-16"><div className="skeleton h-10 w-64 rounded" /></div>}><Page /></Suspense>;
};

const router = createBrowserRouter([
  {
    element: <Shell />,
    children: [
      { path: "/", element: <Home /> },
      { path: "/genie", element: page(() => import("./pages/Chat")) },
      { path: "/explore", element: page(() => import("./pages/Explore")) },
      { path: "/restaurant/:id", element: page(() => import("./pages/Restaurant")) },
      { path: "/orders", element: page(() => import("./pages/Orders")) },
      { path: "/orders/:id", element: page(() => import("./pages/OrderPage")) },
      { path: "/profile", element: page(() => import("./pages/Profile")) },
      { path: "/login", element: page(() => import("./pages/Login")) },
      { path: "/g/:code", element: page(() => import("./pages/Group")) },
      { path: "/credits", element: page(() => import("./pages/Credits")) },
      { path: "*", element: page(() => import("./pages/Missing")) },
    ],
  },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <StoreProvider><RouterProvider router={router} /></StoreProvider>
    </MotionConfig>
  </StrictMode>,
);
