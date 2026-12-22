import { NextResponse, type NextRequest } from "next/server";

/*
 * Cheap gate only: is there an access cookie? The API is the real authority (every call is
 * checked there). Without one we bounce through /refresh, which rotates the refresh cookie
 * (scoped to /api/v1/auth, so it is invisible here) and returns, or sends the user to /login.
 */
export function middleware(req: NextRequest) {
  const { pathname, search } = req.nextUrl;
  const hasAccess = req.cookies.has("dp_access");

  if (pathname === "/login") {
    return hasAccess ? NextResponse.redirect(new URL("/incidents", req.url)) : NextResponse.next();
  }
  if (!hasAccess) {
    const url = new URL("/refresh", req.url);
    url.searchParams.set("next", pathname + search);
    return NextResponse.redirect(url);
  }
  const headers = new Headers(req.headers);
  headers.set("x-pathname", pathname + search);
  return NextResponse.next({ request: { headers } });
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon|refresh).*)"],
};
