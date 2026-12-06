interface Env {
  ASSETS: { fetch(request: Request): Promise<Response> };
  OPENALEX_API_KEY?: string;
  OPENALEX_RATE_LIMITER: {
    limit(options: { key: string }): Promise<{ success: boolean }>;
  };
}

declare const caches: { default: Cache };
interface Context {
  waitUntil(promise: Promise<unknown>): void;
}

const OPENALEX_WORKS = "https://api.openalex.org/works";
const MAX_QUERY_LENGTH = 120;
const MAX_RESULTS = 25;
const SELECT = [
  "id",
  "doi",
  "title",
  "publication_year",
  "authorships",
  "cited_by_count",
  "primary_topic",
].join(",");

function json(body: unknown, status = 200, headers: HeadersInit = {}) {
  return Response.json(body, {
    status,
    headers: {
      "Cache-Control": "public, max-age=60, s-maxage=300",
      "X-Content-Type-Options": "nosniff",
      ...headers,
    },
  });
}

async function searchWorks(
  request: Request,
  env: Env,
  ctx: Context,
): Promise<Response> {
  if (request.method !== "GET") {
    return json({ error: "Only GET is supported." }, 405, { Allow: "GET" });
  }

  const incoming = new URL(request.url);
  const query = incoming.searchParams.get("q")?.trim() ?? "";
  if (query.length < 2 || query.length > MAX_QUERY_LENGTH) {
    return json(
      { error: `Search text must be 2–${MAX_QUERY_LENGTH} characters.` },
      400,
    );
  }

  const requestedLimit = Number(incoming.searchParams.get("limit") ?? "10");
  if (!Number.isInteger(requestedLimit) || requestedLimit < 1) {
    return json({ error: "Limit must be an integer from 1 to 25." }, 400);
  }

  const upstream = new URL(OPENALEX_WORKS);
  upstream.searchParams.set("search", query);
  upstream.searchParams.set(
    "per_page",
    String(Math.min(requestedLimit, MAX_RESULTS)),
  );
  upstream.searchParams.set("select", SELECT);
  if (env.OPENALEX_API_KEY) {
    upstream.searchParams.set("api_key", env.OPENALEX_API_KEY);
  }

  const clientKey = request.headers.get("CF-Connecting-IP") ?? "unknown-client";
  const allowed = await env.OPENALEX_RATE_LIMITER.limit({ key: clientKey });
  if (!allowed.success) {
    return json(
      { error: "Search limit reached. Please wait a minute and try again." },
      429,
      {
        "Retry-After": "60",
      },
    );
  }

  const cacheUrl = new URL(request.url);
  cacheUrl.search = new URLSearchParams({
    q: query,
    limit: String(Math.min(requestedLimit, MAX_RESULTS)),
  }).toString();
  const cacheKey = new Request(cacheUrl.toString());
  const cache = caches.default;
  const cached = await cache.match(cacheKey);
  if (cached) return cached;

  try {
    const response = await fetch(upstream, {
      headers: { Accept: "application/json" },
      signal: AbortSignal.timeout(8000),
    });
    if (!response.ok) {
      const retryAfter = response.headers.get("Retry-After");
      return json(
        {
          error: "OpenAlex could not complete the search.",
          upstream_status: response.status,
          retry_after: retryAfter,
        },
        response.status === 429 ? 429 : 502,
        retryAfter ? { "Retry-After": retryAfter } : {},
      );
    }
    const result = json(await response.json());
    ctx.waitUntil(cache.put(cacheKey, result.clone()));
    return result;
  } catch {
    return json(
      { error: "OpenAlex is temporarily unreachable. Try again shortly." },
      502,
    );
  }
}

export default {
  async fetch(request: Request, env: Env, ctx: Context): Promise<Response> {
    const pathname = new URL(request.url).pathname;
    if (pathname === "/api/openalex/works")
      return searchWorks(request, env, ctx);
    if (pathname.startsWith("/api/"))
      return json({ error: "API route not found." }, 404);
    return env.ASSETS.fetch(request);
  },
};
