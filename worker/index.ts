/// <reference path="../worker-env.d.ts" />

interface Env extends Cloudflare.Env {
  OPENALEX_API_KEY?: string;
  RELEASE_ADMIN_TOKEN?: string;
}

declare const caches: { default: Cache };
interface Context {
  waitUntil(promise: Promise<unknown>): void;
}

const OPENALEX_WORKS = "https://api.openalex.org/works";
const MAX_QUERY_LENGTH = 120;
const MAX_RESULTS = 25;
const CURRENT_RELEASE_KEY = "_control/current.json";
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

function validReleaseId(value: unknown): value is string {
  return typeof value === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(value);
}

function validDigest(value: unknown): value is string {
  return typeof value === "string" && /^[a-f0-9]{64}$/.test(value);
}

function releaseKeys(releaseId: string, sha256: string) {
  const prefix = `releases/${releaseId}/${sha256}`;
  return { atlas: `${prefix}/atlas.json`, manifest: `${prefix}/manifest.json` };
}

async function readJsonObject(object: R2ObjectBody): Promise<unknown> {
  return new Response(object.body).json();
}

async function currentRelease(env: Env) {
  const object = await env.ATLAS_RELEASES.get(CURRENT_RELEASE_KEY);
  if (!object) return { object: null, pointer: null };
  try {
    const pointer = await readJsonObject(object) as Record<string, unknown>;
    return { object, pointer: pointer && validReleaseId(pointer.release_id) && validDigest(pointer.sha256)
      ? pointer : null };
  } catch {
    return { object, pointer: null };
  }
}

async function readPublishedRelease(request: Request, env: Env): Promise<Response> {
  const url = new URL(request.url);
  if (request.method !== "GET") return json({ error: "Only GET is supported." }, 405, { Allow: "GET" });
  if (url.pathname === "/api/releases/current") {
    const { pointer } = await currentRelease(env);
    if (!pointer) return json({ error: "No atlas release has been promoted." }, 404);
    return json(pointer, 200, { "Cache-Control": "no-store" });
  }
  const match = url.pathname.match(/^\/api\/releases\/([A-Za-z0-9][A-Za-z0-9._-]{0,127})\/([a-f0-9]{64})\/(atlas|manifest)\.json$/);
  if (!match) return json({ error: "Release route not found." }, 404);
  const [, releaseId, sha256, kind] = match;
  const keys = releaseKeys(releaseId, sha256);
  const object = await env.ATLAS_RELEASES.get(kind === "atlas" ? keys.atlas : keys.manifest);
  if (!object) return json({ error: "Release artifact not found." }, 404);
  const headers = new Headers();
  object.writeHttpMetadata(headers);
  headers.set("Content-Type", "application/json; charset=utf-8");
  headers.set("ETag", object.httpEtag);
  headers.set("Cache-Control", "public, max-age=31536000, immutable");
  headers.set("X-Content-Type-Options", "nosniff");
  return new Response(object.body, { headers });
}

async function updateReleasePointer(env: Env, releaseId: string, sha256: string,
                                    expectedCurrent: { release_id: string; sha256: string } | null): Promise<Response> {
  const keys = releaseKeys(releaseId, sha256);
  const [manifestObject, atlasObject] = await Promise.all([
    env.ATLAS_RELEASES.get(keys.manifest), env.ATLAS_RELEASES.head(keys.atlas),
  ]);
  if (!manifestObject || !atlasObject) return json({ error: "Upload the release and manifest before promotion." }, 409);
  let manifest: Record<string, unknown>;
  try { manifest = await readJsonObject(manifestObject) as Record<string, unknown>; }
  catch { return json({ error: "Release manifest is invalid JSON." }, 409); }
  if (manifest.release_id !== releaseId || manifest.sha256 !== sha256
      || manifest.bytes !== atlasObject.size || !Number.isSafeInteger(manifest.bytes)) {
    return json({ error: "Release manifest metadata does not match the stored artifact." }, 409);
  }
  const { object: currentObject, pointer: current } = await currentRelease(env);
  if (currentObject && !current) return json({ error: "Current release pointer is invalid; repair it before promotion." }, 409);
  const currentId = current && validReleaseId(current.release_id) ? current.release_id : null;
  const currentSha = current && validDigest(current.sha256) ? current.sha256 : null;
  if (currentId !== expectedCurrent?.release_id || currentSha !== expectedCurrent?.sha256) {
    return json({ error: "The active release changed; reload the pointer and retry with its current ID and digest." }, 409);
  }
  if (currentId === releaseId && current?.sha256 === sha256) {
    return json({ error: "This release is already active." }, 409);
  }
  const previous = current && validReleaseId(current.release_id) && validDigest(current.sha256)
    ? { release_id: current.release_id, sha256: current.sha256 }
    : null;
  const pointer = { release_id: releaseId, sha256, atlas_key: keys.atlas,
    manifest_key: keys.manifest, previous, promoted_at: new Date().toISOString() };
  const condition = new Headers();
  if (currentObject) condition.set("If-Match", currentObject.httpEtag);
  else condition.set("If-None-Match", "*");
  const stored = await env.ATLAS_RELEASES.put(CURRENT_RELEASE_KEY, JSON.stringify(pointer), {
    onlyIf: condition,
    httpMetadata: { contentType: "application/json", cacheControl: "no-store" },
  });
  if (!stored) return json({ error: "Another promotion won the update; reload the active pointer." }, 409);
  return json(pointer, 200, { "Cache-Control": "no-store" });
}

function authorized(request: Request, env: Env) {
  return !!env.RELEASE_ADMIN_TOKEN
    && request.headers.get("Authorization") === `Bearer ${env.RELEASE_ADMIN_TOKEN}`;
}

async function promoteRelease(request: Request, env: Env): Promise<Response> {
  if (request.method !== "POST") return json({ error: "Only POST is supported." }, 405, { Allow: "POST" });
  if (!authorized(request, env)) return json({ error: "Unauthorized." }, 401, { "Cache-Control": "no-store" });
  let body: Record<string, unknown>;
  try { body = await request.json() as Record<string, unknown>; }
  catch { return json({ error: "Request body must be JSON." }, 400); }
  const releaseId = body.release_id;
  const sha256 = body.sha256;
  const expectedCurrent = body.expected_current_release_id;
  const expectedSha = body.expected_current_sha256;
  if (!validReleaseId(releaseId) || !validDigest(sha256)
      || !(expectedCurrent === null || validReleaseId(expectedCurrent))
      || !(expectedCurrent === null ? expectedSha === null : validDigest(expectedSha))) {
    return json({ error: "release_id, sha256, and the expected current ID and digest are required and must be valid." }, 400);
  }
  return updateReleasePointer(env, releaseId, sha256,
    expectedCurrent === null ? null : { release_id: expectedCurrent, sha256: expectedSha as string });
}

async function rollbackRelease(request: Request, env: Env): Promise<Response> {
  if (request.method !== "POST") return json({ error: "Only POST is supported." }, 405, { Allow: "POST" });
  if (!authorized(request, env)) return json({ error: "Unauthorized." }, 401, { "Cache-Control": "no-store" });
  let body: Record<string, unknown>;
  try { body = await request.json() as Record<string, unknown>; }
  catch { return json({ error: "Request body must be JSON." }, 400); }
  const expectedCurrent = body.expected_current_release_id;
  const expectedSha = body.expected_current_sha256;
  if (!validReleaseId(expectedCurrent) || !validDigest(expectedSha)) {
    return json({ error: "expected_current_release_id and expected_current_sha256 are required." }, 400);
  }
  const { pointer } = await currentRelease(env);
  const previous = pointer?.previous as Record<string, unknown> | null | undefined;
  if (!pointer || !previous || !validReleaseId(previous.release_id) || !validDigest(previous.sha256)) {
    return json({ error: "There is no valid previous release to restore." }, 409);
  }
  return updateReleasePointer(env, previous.release_id, previous.sha256,
    { release_id: expectedCurrent, sha256: expectedSha });
}

export default {
  async fetch(request: Request, env: Env, ctx: Context): Promise<Response> {
    const pathname = new URL(request.url).pathname;
    if (pathname === "/api/openalex/works")
      return searchWorks(request, env, ctx);
    if (pathname === "/api/releases/promote") return promoteRelease(request, env);
    if (pathname === "/api/releases/rollback") return rollbackRelease(request, env);
    if (pathname === "/api/releases/current" || pathname.startsWith("/api/releases/"))
      return readPublishedRelease(request, env);
    if (pathname.startsWith("/api/"))
      return json({ error: "API route not found." }, 404);
    return env.ASSETS.fetch(request);
  },
};
