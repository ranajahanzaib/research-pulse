"use client";

import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

type OpenAlexWork = {
  id: string;
  doi: string | null;
  title: string | null;
  publication_year: number | null;
  cited_by_count: number;
  authorships: { author: { display_name: string } }[];
  primary_topic: { display_name: string } | null;
};

type OpenAlexResponse = { meta: { count: number }; results: OpenAlexWork[] };

async function searchOpenAlex(query: string): Promise<OpenAlexResponse> {
  const response = await fetch(
    `/api/openalex/works?q=${encodeURIComponent(query)}&limit=15`,
  );
  const payload = (await response.json()) as
    | OpenAlexResponse
    | { error?: string };
  if (!response.ok) {
    throw new Error("error" in payload ? payload.error : "Search failed.");
  }
  return payload as OpenAlexResponse;
}

export function OpenAlexSearch() {
  const [input, setInput] = useState("climate change");
  const [submittedQuery, setSubmittedQuery] = useState("climate change");
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: ["openalex-works", submittedQuery],
    queryFn: () => searchOpenAlex(submittedQuery),
    staleTime: 5 * 60 * 1000,
    retry: 1,
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = input.trim();
    if (next.length >= 2 && next.length <= 120) setSubmittedQuery(next);
  }

  return (
    <section className="openalex-panel" aria-label="Live OpenAlex works search">
      <div className="openalex-search-head">
        <form onSubmit={submit}>
          <label htmlFor="openalex-query">Search OpenAlex works</label>
          <div className="openalex-search-controls">
            <input
              id="openalex-query"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              maxLength={120}
              minLength={2}
              required
            />
            <button type="submit" disabled={isFetching}>
              Search
            </button>
          </div>
        </form>
        <p>
          Live results via this Worker proxy · no account or database required.
        </p>
      </div>

      {isFetching && <p className="openalex-state">Searching OpenAlex…</p>}
      {error && (
        <div className="openalex-state openalex-error" role="status">
          <span>
            {error instanceof Error ? error.message : "OpenAlex search failed."}{" "}
            The atlas charts remain available with the bundled demo data.
          </span>
          <button type="button" onClick={() => void refetch()}>
            Retry
          </button>
        </div>
      )}
      {data && !isFetching && (
        <>
          <div className="openalex-result-count">
            Showing {data.results.length} of {data.meta.count.toLocaleString()}{" "}
            matching works
          </div>
          <div className="openalex-results">
            {data.results.map((work) => {
              const authorNames = work.authorships
                ?.slice(0, 3)
                .map((item) => item.author?.display_name)
                .filter(Boolean);
              return (
                <article className="openalex-work" key={work.id}>
                  <a
                    href={work.doi || work.id}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {work.title || "Untitled work"}
                  </a>
                  <div>
                    {authorNames?.join(", ") || "Authors unavailable"}
                    {authorNames && work.authorships.length > 3
                      ? " et al."
                      : ""}
                  </div>
                  <small>
                    {work.publication_year ?? "Year unavailable"}
                    {work.primary_topic?.display_name
                      ? ` · ${work.primary_topic.display_name}`
                      : ""}
                    {` · ${work.cited_by_count.toLocaleString()} citations`}
                  </small>
                </article>
              );
            })}
            {data.results.length === 0 && (
              <p className="openalex-state">No works matched this search.</p>
            )}
          </div>
          <p className="openalex-attribution">
            Metadata from OpenAlex. Results are a bounded search response, not a
            complete corpus or a representative sample.
          </p>
        </>
      )}
    </section>
  );
}
