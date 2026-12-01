import { timingSafeEqual } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";

const challenge = 'Basic realm="Trading Assistant preview", charset="UTF-8"';

export function proxy(request: NextRequest) {
  const password = process.env.APP_PASSWORD;
  if (!password) {
    return process.env.NODE_ENV === "production"
      ? NextResponse.json({ error: "The preview password is not configured." }, { status: 503 })
      : NextResponse.next();
  }

  const authorization = request.headers.get("authorization") ?? "";
  if (authorization.startsWith("Basic ")) {
    try {
      const credentials = Buffer.from(authorization.slice(6), "base64").toString("utf8");
      const separator = credentials.indexOf(":");
      const username = separator >= 0 ? credentials.slice(0, separator) : "";
      const suppliedPassword = Buffer.from(separator >= 0 ? credentials.slice(separator + 1) : "");
      const expectedPassword = Buffer.from(password);
      if (username === "research" && suppliedPassword.length === expectedPassword.length &&
          timingSafeEqual(suppliedPassword, expectedPassword)) {
        return NextResponse.next();
      }
    } catch {
      // Malformed credentials receive the same challenge as an incorrect password.
    }
  }

  return new NextResponse("Authentication required.", {
    status: 401,
    headers: { "WWW-Authenticate": challenge, "Cache-Control": "no-store" },
  });
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|icon.svg).*)"],
};
