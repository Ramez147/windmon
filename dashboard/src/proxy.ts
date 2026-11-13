// Gate for the dashboard pages (M14): without a valid session cookie every page except the
// landing page, the sign-in page and the health check redirects to /anmelden?next=<path>.
import { NextResponse, type NextRequest } from "next/server";

import { authEnv, HOME, SESSION_COOKIE, sessionValid } from "@/lib/session";

const PUBLIC = new Set(["/", "/anmelden", "/healthz"]);

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const signedIn = sessionValid(request.cookies.get(SESSION_COOKIE)?.value, authEnv());
  if (pathname === "/anmelden" && signedIn) {
    return NextResponse.redirect(new URL(HOME, request.url));
  }
  if (PUBLIC.has(pathname) || signedIn) return NextResponse.next();
  const target = new URL("/anmelden", request.url);
  target.searchParams.set("next", `${pathname}${search}`);
  return NextResponse.redirect(target);
}

export const config = {
  // not for assets: scripts, styles, fonts and the icon must load on the public pages
  matcher: ["/((?!_next/|icon.svg|favicon.ico|.*\\.(?:png|jpg|svg|webp|woff2?)$).*)"],
};
