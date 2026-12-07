import { Link, Outlet, createRootRoute, createRoute, createRouter, notFound } from "@tanstack/react-router";
import { AppShell } from "@/components/x/AppShell";
import { Diagnostics } from "@/components/x/Diagnostics";
import { ProductSection } from "@/components/x/Sections";
import { AudioStudio, InputStudio, ScreenStudio } from "@/components/x/Studios";
import { Toaster } from "@/components/ui/sonner";
import { findPage, XflashProvider } from "@/lib/xflash";

function NotFoundComponent() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4">
      <div className="max-w-md text-center">
        <h1 className="text-7xl font-bold text-foreground">404</h1>
        <h2 className="mt-4 text-xl font-semibold text-foreground">Page not found</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          The diagnostic section you requested doesn’t exist.
        </p>
        <div className="mt-6">
          <Link to="/" className="x-btn x-btn-p">
            Return to Diagnostics
          </Link>
        </div>
      </div>
    </div>
  );
}

const rootRoute = createRootRoute({
  component: () => (
    <XflashProvider>
      <Outlet />
      <Toaster theme="dark" />
    </XflashProvider>
  ),
  notFoundComponent: NotFoundComponent,
});

const shellRoute = createRoute({
  getParentRoute: () => rootRoute,
  id: "_x",
  component: () => (
    <AppShell>
      <Outlet />
    </AppShell>
  ),
});

const indexRoute = createRoute({
  getParentRoute: () => shellRoute,
  path: "/",
  component: Diagnostics,
});

const sectionRoute = createRoute({
  getParentRoute: () => shellRoute,
  path: "/$section",
  loader: ({ params }) => {
    const page = findPage(params.section);
    if (!page) throw notFound();
    return { id: page.id, label: page.label };
  },
  component: SectionPage,
});

function SectionPage() {
  const { id, label } = sectionRoute.useLoaderData();
  if (id === "screen") return <ScreenStudio />;
  if (id === "audio") return <AudioStudio />;
  if (id === "input") return <InputStudio />;
  return <ProductSection key={id} id={id} label={label} />;
}

export const routeTree = rootRoute.addChildren([shellRoute.addChildren([indexRoute, sectionRoute])]);

export function createAppRouter() {
  return createRouter({
    routeTree,
    scrollRestoration: true,
    defaultNotFoundComponent: NotFoundComponent,
  });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
