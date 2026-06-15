import type { CommitmentStatus } from "../types";

export type StatusColor = "green" | "yellow" | "red" | "gray";

export function statusColor(status: CommitmentStatus | undefined): StatusColor {
  if (status === undefined) {
    return "gray";
  }

  switch (status) {
    case "on_track":
    case "open":
    case "completed":
      return "green";
    case "approaching":
    case "due_today":
      return "yellow";
    case "overdue":
      return "red";
    case "pending_identity":
    case "disputed":
    case "withdrawn":
    case "renegotiated":
      return "gray";
    default:
      return "gray";
  }
}

export function statusHex(color: StatusColor): string {
  switch (color) {
    case "green":
      return "#22c55e";
    case "yellow":
      return "#eab308";
    case "red":
      return "#ef4444";
    case "gray":
      return "#9ca3af";
  }
}

export function statusBadgeClass(color: StatusColor): string {
  return `badge badge-${color}`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) {
    return "—";
  }
  return new Date(iso).toLocaleString();
}

export function formatMs(ms: number): string {
  const totalSeconds = Math.floor(ms / 1000);
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

export function commitmentIdFromNodeId(nodeId: string): string | null {
  if (!nodeId.startsWith("commitment:")) {
    return null;
  }
  return nodeId.slice("commitment:".length);
}

export function personIdFromNodeId(nodeId: string): string | null {
  if (!nodeId.startsWith("person:")) {
    return null;
  }
  return nodeId.slice("person:".length);
}
