import { useState } from "react";

import { CommitmentDrawer } from "../components/CommitmentDrawer";
import { CommitmentGraph, useCommitmentGraphData } from "../components/CommitmentGraph";
import { DisputeReviewQueue } from "../components/DisputeReviewQueue";
import { PendingIdentityPanel } from "../components/PendingIdentityPanel";
import { RagSearchPanel } from "../components/RagSearchPanel";

export function DashboardPage(): JSX.Element {
  const { nodes, edges, loading, error, refresh } = useCommitmentGraphData();
  const [selectedCommitmentId, setSelectedCommitmentId] = useState<string | null>(null);

  return (
    <div className="page">
      <div className="page-header" style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start" }}>
        <div>
          <h1>Commitment Graph</h1>
          <p>Team view groups each person into a community. Shared tasks sit between communities.</p>
        </div>
        <button type="button" className="btn btn-sm" onClick={refresh} disabled={loading}>
          Refresh
        </button>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <div style={{ display: "grid", gridTemplateColumns: "1fr 320px", gap: "1rem" }}>
        <div>
          {loading ? (
            <div className="card" style={{ height: 520, display: "flex", alignItems: "center", justifyContent: "center" }}>
              <p className="empty-state">Loading graph…</p>
            </div>
          ) : (
            <CommitmentGraph
              nodes={nodes}
              edges={edges}
              onCommitmentSelect={setSelectedCommitmentId}
            />
          )}

          <div style={{ display: "flex", gap: 8, marginTop: 12, fontSize: "0.8rem", color: "#666" }}>
            <LegendItem color="#22c55e" label="On track" />
            <LegendItem color="#eab308" label="Approaching / due" />
            <LegendItem color="#ef4444" label="Overdue" />
            <LegendItem color="#9ca3af" label="Pending / disputed" />
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          <PendingIdentityPanel
            onResolved={refresh}
            onSelect={setSelectedCommitmentId}
          />
          <DisputeReviewQueue
            nodes={nodes}
            onResolved={refresh}
            onSelect={setSelectedCommitmentId}
          />
          <RagSearchPanel />
        </div>
      </div>

      <CommitmentDrawer
        commitmentId={selectedCommitmentId}
        onClose={() => setSelectedCommitmentId(null)}
        onUpdated={refresh}
      />
    </div>
  );
}

function LegendItem({ color, label }: { color: string; label: string }): JSX.Element {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
      <span style={{ width: 10, height: 10, borderRadius: 2, background: color }} />
      {label}
    </span>
  );
}
