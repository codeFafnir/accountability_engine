import { FormEvent, useState } from "react";

import { api } from "../api/client";
import type { RagCorpus, RagSearchResult } from "../types";
import { formatMs } from "../utils/status";

export function RagSearchPanel(): JSX.Element {
  const [query, setQuery] = useState("");
  const [corpus, setCorpus] = useState<RagCorpus>("all");
  const [topK, setTopK] = useState(5);
  const [results, setResults] = useState<RagSearchResult[]>([]);
  const [searchedQuery, setSearchedQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    if (!query.trim()) {
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const response = await api.ragSearch({
        corpus,
        query: query.trim(),
        top_k: topK,
      });
      setResults(response.results);
      setSearchedQuery(response.query);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed");
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="card">
      <div className="card-title">RAG Search</div>

      <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div className="form-group">
          <label htmlFor="rag-query">Query</label>
          <input
            id="rag-query"
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="e.g. API spec by Friday"
          />
        </div>

        <div className="form-row">
          <div className="form-group" style={{ flex: 1 }}>
            <label htmlFor="rag-corpus">Corpus</label>
            <select
              id="rag-corpus"
              value={corpus}
              onChange={(e) => setCorpus(e.target.value as RagCorpus)}
            >
              <option value="all">All</option>
              <option value="transcripts">Transcripts</option>
              <option value="commitments">Commitments</option>
            </select>
          </div>
          <div className="form-group" style={{ width: 100 }}>
            <label htmlFor="rag-top-k">Top K</label>
            <input
              id="rag-top-k"
              type="number"
              min={1}
              max={20}
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
            />
          </div>
        </div>

        <button type="submit" className="btn btn-primary" disabled={loading || !query.trim()}>
          {loading ? "Searching…" : "Search"}
        </button>
      </form>

      {error && <div className="error-banner" style={{ marginTop: 12 }}>{error}</div>}

      {searchedQuery && !loading && (
        <div style={{ marginTop: 16 }}>
          <p style={{ fontSize: "0.85rem", color: "#666", marginBottom: 12 }}>
            {results.length} result{results.length !== 1 ? "s" : ""} for &ldquo;{searchedQuery}&rdquo;
          </p>

          {results.length === 0 && <p className="empty-state">No matches found.</p>}

          <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 10 }}>
            {results.map((result, index) => (
              <li
                key={`${result.metadata.corpus}-${index}`}
                style={{ padding: "0.75rem", background: "#f9fafb", borderRadius: 6, fontSize: "0.9rem" }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                  <span style={{ fontSize: "0.8rem", color: "#666" }}>
                    {result.metadata.corpus}
                    {result.metadata.speaker_label && ` · ${result.metadata.speaker_label}`}
                  </span>
                  <span style={{ fontSize: "0.8rem", fontWeight: 500 }}>
                    {(result.score * 100).toFixed(0)}%
                  </span>
                </div>
                <p style={{ margin: 0, lineHeight: 1.4 }}>{result.text}</p>
                <div style={{ fontSize: "0.75rem", color: "#888", marginTop: 6 }}>
                  {result.metadata.start_ms !== undefined && formatMs(result.metadata.start_ms)}
                  {result.metadata.segment_index !== undefined && ` · seg ${result.metadata.segment_index}`}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
