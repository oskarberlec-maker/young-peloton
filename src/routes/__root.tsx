import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  Outlet,
  createRootRouteWithContext,
  useRouter,
  useRouterState,
  HeadContent,
  Scripts,
  type ErrorComponentProps,
} from "@tanstack/react-router";
import { type ReactNode } from "react";

import appCss from "../styles.css?url";
import { PwaRuntime } from "@/components/PwaRuntime";
import { SeasonRidge } from "@/components/SeasonProfile";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { LangProvider, langFromSearch, useLang, withLang } from "../lib/i18n";
import { useT } from "../lib/translate";
import { OG_IMAGE, SITE_NAME } from "../lib/site";

function NotFoundComponent() {
  const t = useT();
  const { lang } = useLang();
  return (
    <main className="flex min-h-screen flex-col [&>footer]:mt-0 [&>footer]:grow">
      <SiteHeader>
        <div className="yp-wrap yp-page-title">
          <h1 className="yp-title">{t("Page not found")}</h1>
          <p className="text-lg">{t("This page doesn’t exist or has been moved.")}</p>
          <a href={withLang("/", lang)} className="yp-button yp-button-solid">
            {t("Back to Young Peloton")}
          </a>
        </div>
        <SeasonRidge />
      </SiteHeader>
      <SiteFooter />
    </main>
  );
}

function ErrorComponent({ error, reset }: ErrorComponentProps) {
  console.error(error);
  const router = useRouter();
  const t = useT();
  const { lang } = useLang();

  return (
    <div className="yp-sky flex min-h-screen items-center px-6">
      <div className="mx-auto w-full max-w-2xl">
        <h1 className="yp-title yp-title-long">
          {t("This page couldn’t load")}
        </h1>
        <p className="mt-4 text-lg">
          {t("Something went wrong. Try again or return to Young Peloton.")}
        </p>
        <div className="mt-7 flex flex-wrap gap-3">
          <button
            onClick={() => {
              router.invalidate();
              reset();
            }}
            className="yp-button yp-button-solid"
          >
            {t("Try again")}
          </button>
          <a
            href={withLang("/", lang)}
            className="yp-button"
          >
            {t("Back to Young Peloton")}
          </a>
        </div>
      </div>
    </div>
  );
}

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  head: () => ({
    meta: [
      { charSet: "utf-8" },
      { name: "viewport", content: "width=device-width, initial-scale=1" },
      { property: "og:site_name", content: SITE_NAME },
      { property: "og:type", content: "website" },
      { property: "og:image", content: OG_IMAGE },
      { property: "og:image:width", content: "1200" },
      { property: "og:image:height", content: "630" },
      { property: "og:image:alt", content: "Young Peloton — European U19 cycling race calendar" },
      { name: "twitter:card", content: "summary_large_image" },
      { name: "twitter:image", content: OG_IMAGE },
      { name: "theme-color", content: "#16ddf8" },
      { name: "apple-mobile-web-app-capable", content: "yes" },
      { name: "apple-mobile-web-app-title", content: "Young Peloton" },
    ],
    links: [
      {
        rel: "stylesheet",
        href: appCss,
      },
      ...["special-gothic-latin", "special-gothic-expanded-latin"].map((font) => ({
        rel: "preload",
        href: `/fonts/${font}.woff2`,
        as: "font",
        type: "font/woff2",
        crossOrigin: "anonymous" as const,
      })),
      { rel: "icon", href: "/favicon.png", type: "image/png", sizes: "192x192" },
      { rel: "manifest", href: "/manifest.webmanifest" },
      { rel: "apple-touch-icon", href: "/icons/icon-192.png", sizes: "192x192" },
    ],
  }),
  shellComponent: RootShell,
  component: RootComponent,
  notFoundComponent: NotFoundComponent,
  errorComponent: ErrorComponent,
});

function RootShell({ children }: { children: ReactNode }) {
  const lang = useRouterState({ select: (s) => langFromSearch(s.location.search) });
  return (
    <html lang={lang}>
      <head>
        <HeadContent />
      </head>
      <body>
        <LangProvider initial={lang}>{children}</LangProvider>
        <Scripts />
      </body>
    </html>
  );
}

function RootComponent() {
  const { queryClient } = Route.useRouteContext();

  return (
    <QueryClientProvider client={queryClient}>
      <PwaRuntime />
      <Outlet />
    </QueryClientProvider>
  );
}
