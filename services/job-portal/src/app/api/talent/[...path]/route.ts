import { NextRequest } from "next/server";

// Keep the browser on the Talent Portal origin. This avoids exposing a direct
// backend URL to candidates, centralises CORS, and lets Docker use its internal
// service hostname while local development uses 127.0.0.1.
const upstream = (process.env.TALENT_API_INTERNAL_URL ?? "http://127.0.0.1:8300").replace(/\/$/, "");

async function forward(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const url = new URL(`${upstream}/${path.join("/")}`);
  url.search = request.nextUrl.search;
  const headers = new Headers();
  for (const name of ["content-type", "x-talent-role", "x-talent-actor"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const body = request.method === "GET" || request.method === "HEAD" ? undefined : await request.arrayBuffer();
  const response = await fetch(url, { method: request.method, headers, body, cache: "no-store" });
  return new Response(response.body, { status: response.status, headers: { "content-type": response.headers.get("content-type") ?? "application/json" } });
}

export const GET = forward;
export const POST = forward;
export const PATCH = forward;
