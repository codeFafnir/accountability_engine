import { useState } from "react";

import { api } from "../api/client";
import type { GraphNode } from "../types";
import { commitmentIdFromNodeId, formatDate, statusBadgeClass, statusColor } from "../utils/status";

interface DisputeReviewQueueProps {
  nodes: GraphNode[];
  onResolved?: () => void;
  onSelect?: (commitmentId: string) => void;
}

export function DisputeReviewQueue({
  nodes,
  onResolved,
  onSelect,
}: DisputeReviewQueueProps): JSX.Element {
  const [processing, setProcessing] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const disputed = nodes.filter(
    (node) => node.type === "commitment" && node.status === "disputed",
  );

  const handleResolve = async (
    nodeId: string,
    action: "confirm" | "withdraw",
  ): Promise<void> => {
    const commitmentId = commitmentIdFromNodeId(nodeId);
    if (!commitmentId) {
      return;
    }

    setProcessing(commitmentId);
    setError(null);
    try {
      await api.resolveDispute(commitmentId, { action });
      onResolved?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Resolution failed");
    } finally {
      setProcessing(null);
    }
  };

  return (
    <section className="card">
      <div className="card-title">Dispute Review</div>
      {error && <div className="error-banner" style={{ marginBottom: 12 }}>{error}</div>}

      {disputed.length === 0 && (
        <p className="empty-state">No disputed commitments.</p>
      )}

      {disputed.length > 0 && (
        <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 12 }}>
          {disputed.map((node) => {
            const commitmentId = commitmentIdFromNodeId(node.id);
            return (
              <li
                key={node.id}
                style={{ padding: "0.75rem", background: "#fef2f2", borderRadius: 6, border: "1px solid #fecaca" }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8, marginBottom: 8 }}>
                  <button
                    type="button"
                    onClick={() => commitmentId && onSelect?.(commitmentId)}
                    style={{
                      background: "none",
                      border: "none",
                      padding: 0,
                      textAlign: "left",
                      cursor: "pointer",
                      fontWeight: 500,
                      fontSize: "0.9rem",
                    }}
                  >
                    {node.label}
                  </button>
                  <span className={statusBadgeClass(statusColor(node.status))}>disputed</span>
                </div>
                {node.deadline_at && (
                  <p style={{ fontSize: "0.8rem", color: "#666", marginBottom: 8 }}>
                    Due {formatDate(node.deadline_at)}
                  </p>
                )}
                <div style={{ display: "flex", gap: 8 }}>
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    disabled={processing === commitmentId}
                    onClick={() => handleResolve(node.id, "confirm")}
                  >
                    Confirm valid
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm btn-danger"
                    disabled={processing === commitmentId}
                    onClick={() => handleResolve(node.id, "withdraw")}
                  >
                    Withdraw
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
