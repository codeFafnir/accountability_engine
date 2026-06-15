import { useCallback, useEffect, useMemo, useState } from "react";
import ReactFlow, {
  Background,
  Controls,
  useEdgesState,
  useNodesState,
  type Edge,
  type Node,
  type NodeMouseHandler,
  type ReactFlowInstance,
} from "reactflow";
import "reactflow/dist/style.css";

import { api } from "../api/client";
import type { CommitmentStatus, GraphEdge, GraphNode } from "../types";
import {
  commitmentIdFromNodeId,
  formatDate,
  statusColor,
  statusHex,
} from "../utils/status";

interface CommitmentGraphProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  onCommitmentSelect: (commitmentId: string) => void;
  height?: number;
}

interface PersonSummary {
  id: string;
  label: string;
  taskCount: number;
}

interface VisualCommitmentGroup {
  id: string;
  label: string;
  status: CommitmentStatus | undefined;
  deadlineAt: string | null | undefined;
  memberIds: string[];
  primaryCommitmentId: string;
  count: number;
  connectedPeople: string[];
  meetingTitle: string | null | undefined;
}

interface VisualPersonGroup {
  id: string;
  label: string;
  memberIds: string[];
  taskCount: number;
}

interface PersonColorScheme {
  background: string;
  border: string;
  edge: string;
  summaryBackground: string;
}

const PERSON_COLOR_PALETTE = [
  "#6366f1",
  "#db2777",
  "#0d9488",
  "#ea580c",
  "#7c3aed",
  "#0891b2",
  "#be123c",
  "#65a30d",
  "#2563eb",
  "#c026d3",
];

function hashString(value: string): number {
  let hash = 0;
  for (let index = 0; index < value.length; index += 1) {
    hash = value.charCodeAt(index) + ((hash << 5) - hash);
  }
  return Math.abs(hash);
}

function hexToRgba(hex: string, alpha: number): string {
  const normalized = hex.replace("#", "");
  const red = Number.parseInt(normalized.slice(0, 2), 16);
  const green = Number.parseInt(normalized.slice(2, 4), 16);
  const blue = Number.parseInt(normalized.slice(4, 6), 16);
  return `rgba(${red}, ${green}, ${blue}, ${alpha})`;
}

function buildPersonColorMap(personGroups: VisualPersonGroup[]): Map<string, PersonColorScheme> {
  const colorMap = new Map<string, PersonColorScheme>();

  personGroups.forEach((person, index) => {
    const base = PERSON_COLOR_PALETTE[(hashString(person.id) + index) % PERSON_COLOR_PALETTE.length];
    colorMap.set(person.id, {
      background: hexToRgba(base, 0.12),
      border: base,
      edge: base,
      summaryBackground: hexToRgba(base, 0.1),
    });
    colorMap.set(normalizeKey(person.label), colorMap.get(person.id)!);
  });

  return colorMap;
}

function commitmentDescription(label: string): string {
  return label.split("\n")[0].trim();
}

function normalizeKey(text: string): string {
  return text.trim().toLowerCase();
}

function normalizeCommitmentDescription(text: string): string {
  return text
    .trim()
    .toLowerCase()
    .replace(/\s+/g, " ")
    .replace(/[.!?,;:"'()[\]-]+$/g, "")
    .replace(/^[.!?,;:"'()[\]-]+/g, "")
    .trim();
}

function statusRank(status: CommitmentStatus | undefined): number {
  switch (status) {
    case "overdue":
      return 0;
    case "due_today":
      return 1;
    case "approaching":
      return 2;
    case "disputed":
      return 3;
    case "pending_identity":
      return 4;
    case "open":
    case "on_track":
      return 5;
    default:
      return 6;
  }
}

function earlierDeadline(
  candidate: string | null | undefined,
  current: string | null | undefined,
): string | null | undefined {
  if (!candidate) {
    return current;
  }
  if (!current) {
    return candidate;
  }
  return new Date(candidate) <= new Date(current) ? candidate : current;
}

type GraphViewMode = "team" | "individual";

function buildPersonSummaries(personGroups: VisualPersonGroup[]): PersonSummary[] {
  return personGroups.map((person) => ({
    id: person.id,
    label: person.label,
    taskCount: person.taskCount,
  }));
}

function filterForIndividualView(
  personGroupId: string,
  personGroups: VisualPersonGroup[],
  commitmentGroups: VisualCommitmentGroup[],
  visualEdges: GraphEdge[],
): {
  personGroups: VisualPersonGroup[];
  commitmentGroups: VisualCommitmentGroup[];
  visualEdges: GraphEdge[];
} {
  const connectedCommitmentIds = new Set(
    visualEdges
      .filter((edge) => edge.source === personGroupId)
      .map((edge) => edge.target),
  );

  return {
    personGroups: personGroups.filter((person) => person.id === personGroupId),
    commitmentGroups: commitmentGroups.filter((commitment) =>
      connectedCommitmentIds.has(commitment.id),
    ),
    visualEdges: visualEdges.filter(
      (edge) =>
        edge.source === personGroupId && connectedCommitmentIds.has(edge.target),
    ),
  };
}

function buildVisualGroups(
  graphNodes: GraphNode[],
  graphEdges: GraphEdge[],
): {
  personGroups: VisualPersonGroup[];
  commitmentGroups: VisualCommitmentGroup[];
  visualEdges: GraphEdge[];
  personSummaries: PersonSummary[];
} {
  const people = graphNodes.filter((node) => node.type === "person");
  const commitments = graphNodes.filter((node) => node.type === "commitment");

  const personIdToGroup = new Map<string, string>();
  const personGroups = new Map<string, VisualPersonGroup>();

  for (const person of people) {
    const groupKey = normalizeKey(person.label);
    const groupId = `person-group:${groupKey}`;
    personIdToGroup.set(person.id, groupId);

    const existing = personGroups.get(groupId);
    if (existing) {
      existing.memberIds.push(person.id);
      continue;
    }

    personGroups.set(groupId, {
      id: groupId,
      label: person.label,
      memberIds: [person.id],
      taskCount: 0,
    });
  }

  const commitmentIdToGroup = new Map<string, string>();
  const commitmentGroups = new Map<string, VisualCommitmentGroup>();

  for (const commitment of commitments) {
    const description = commitmentDescription(commitment.label);
    const groupKey = normalizeCommitmentDescription(description);
    const groupId = `commitment-group:${groupKey}`;
    commitmentIdToGroup.set(commitment.id, groupId);

    const existing = commitmentGroups.get(groupId);
    if (existing) {
      existing.memberIds.push(commitment.id);
      existing.count += 1;
      existing.deadlineAt = earlierDeadline(commitment.deadline_at, existing.deadlineAt);
      if (statusRank(commitment.status) < statusRank(existing.status)) {
        existing.status = commitment.status;
        existing.primaryCommitmentId = commitmentIdFromNodeId(commitment.id) ?? existing.primaryCommitmentId;
      }
      continue;
    }

    commitmentGroups.set(groupId, {
      id: groupId,
      label: description,
      status: commitment.status,
      deadlineAt: commitment.deadline_at,
      memberIds: [commitment.id],
      primaryCommitmentId: commitmentIdFromNodeId(commitment.id) ?? "",
      count: 1,
      connectedPeople: [],
      meetingTitle: commitment.meeting_title,
    });
  }

  const ownerTaskCounts = new Map<string, number>();
  const edgeKeys = new Set<string>();
  const visualEdges: GraphEdge[] = [];
  const commitmentPeople = new Map<string, Set<string>>();

  for (const edge of graphEdges) {
    const sourceGroup = personIdToGroup.get(edge.source);
    const targetGroup = commitmentIdToGroup.get(edge.target);

    if (edge.type === "owns") {
      ownerTaskCounts.set(edge.source, (ownerTaskCounts.get(edge.source) ?? 0) + 1);
    }

    if (sourceGroup === undefined || targetGroup === undefined) {
      continue;
    }

    const edgeKey = `${sourceGroup}|${targetGroup}|${edge.type}`;
    if (edgeKeys.has(edgeKey)) {
      continue;
    }
    edgeKeys.add(edgeKey);

    visualEdges.push({
      id: edgeKey,
      source: sourceGroup,
      target: targetGroup,
      type: edge.type,
    });

    const personGroup = personGroups.get(sourceGroup);
    if (personGroup) {
      const peopleOnCommitment = commitmentPeople.get(targetGroup) ?? new Set<string>();
      peopleOnCommitment.add(personGroup.label);
      commitmentPeople.set(targetGroup, peopleOnCommitment);
    }
  }

  for (const group of commitmentGroups.values()) {
    group.connectedPeople = [...(commitmentPeople.get(group.id) ?? new Set<string>())].sort();
  }

  for (const group of personGroups.values()) {
    group.taskCount = group.memberIds.reduce(
      (total, personId) => total + (ownerTaskCounts.get(personId) ?? 0),
      0,
    );
  }

  const sortedPersonGroups = [...personGroups.values()]
    .filter((group) => group.taskCount > 0)
    .sort((left, right) => {
      if (right.taskCount !== left.taskCount) {
        return right.taskCount - left.taskCount;
      }
      return left.label.localeCompare(right.label);
    });

  const sortedCommitmentGroups = [...commitmentGroups.values()].sort((left, right) => {
    const rankDiff = statusRank(left.status) - statusRank(right.status);
    if (rankDiff !== 0) {
      return rankDiff;
    }
    return left.label.localeCompare(right.label);
  });

  const personSummaries = buildPersonSummaries(sortedPersonGroups);

  return {
    personGroups: sortedPersonGroups,
    commitmentGroups: sortedCommitmentGroups,
    visualEdges,
    personSummaries,
  };
}

function buildCommitmentNode(
  commitment: VisualCommitmentGroup,
  position: { x: number; y: number },
  width: number,
): Node {
  const color = statusColor(commitment.status);
  return {
    id: commitment.id,
    type: "default",
    position,
    zIndex: 2,
    data: {
      label: (
        <div className="graph-commitment-node">
          <div className="graph-commitment-node__header">
            <span className="graph-commitment-node__title">{commitment.label}</span>
            {commitment.count > 1 && (
              <span className="graph-commitment-node__duplicate">×{commitment.count}</span>
            )}
          </div>
          {commitment.connectedPeople.length > 1 && (
            <span className="graph-commitment-node__shared">
              Shared: {commitment.connectedPeople.join(", ")}
            </span>
          )}
          {commitment.status && (
            <span className="graph-commitment-node__status">
              {commitment.status.replace(/_/g, " ")}
            </span>
          )}
          {commitment.deadlineAt && (
            <span className="graph-commitment-node__due">
              Due {formatDate(commitment.deadlineAt)}
            </span>
          )}
          {commitment.meetingTitle && (
            <span
              style={{
                display: "block",
                fontSize: "0.68rem",
                color: "#1d4ed8",
                background: "#eff6ff",
                borderRadius: 3,
                padding: "1px 5px",
                marginTop: 4,
              }}
            >
              {commitment.meetingTitle}
            </span>
          )}
        </div>
      ),
      primaryCommitmentId: commitment.primaryCommitmentId,
    },
    style: {
      background: "#fff",
      border: `2px solid ${statusHex(color)}`,
      borderRadius: 16,
      padding: "10px 14px",
      width,
      cursor: "pointer",
    },
  };
}

function buildPersonHeadNode(
  person: VisualPersonGroup,
  position: { x: number; y: number },
  personColors: Map<string, PersonColorScheme>,
): Node {
  const colors = personColors.get(person.id);
  return {
    id: person.id,
    type: "default",
    position,
    zIndex: 2,
    data: {
      label: (
        <div className="graph-person-node">
          <span className="graph-person-node__name">{person.label}</span>
          <span className="graph-person-node__count">
            {person.taskCount} {person.taskCount === 1 ? "task" : "tasks"}
          </span>
        </div>
      ),
    },
    style: {
      background: colors?.background ?? "#f8fafc",
      border: `2px solid ${colors?.border ?? "#e2e8f0"}`,
      borderRadius: 16,
      padding: "10px 14px",
      width: 200,
      boxShadow: colors ? `0 2px 8px ${hexToRgba(colors.border, 0.15)}` : undefined,
    },
  };
}

function getCommitmentPersonGroups(
  commitmentId: string,
  visualEdges: GraphEdge[],
  personGroupIds: Set<string>,
): string[] {
  return [
    ...new Set(
      visualEdges
        .filter((edge) => edge.target === commitmentId && personGroupIds.has(edge.source))
        .map((edge) => edge.source),
    ),
  ];
}

function layoutTeamCommunityNodes(
  personGroups: VisualPersonGroup[],
  commitmentGroups: VisualCommitmentGroup[],
  visualEdges: GraphEdge[],
  personColors: Map<string, PersonColorScheme>,
): Node[] {
  const COMMUNITY_WIDTH = 300;
  const COMMUNITY_GAP = 160;
  const TASK_ROW_GAP = 78;
  const PERSON_HEAD_OFFSET = 56;
  const TASK_WIDTH = 260;
  const personGroupIds = new Set(personGroups.map((person) => person.id));

  const exclusiveByPerson = new Map<string, VisualCommitmentGroup[]>();
  const sharedCommitments: VisualCommitmentGroup[] = [];

  for (const commitment of commitmentGroups) {
    const connected = getCommitmentPersonGroups(commitment.id, visualEdges, personGroupIds);
    if (connected.length <= 1) {
      const personId = connected[0];
      if (personId) {
        const tasks = exclusiveByPerson.get(personId) ?? [];
        tasks.push(commitment);
        exclusiveByPerson.set(personId, tasks);
      }
      continue;
    }
    sharedCommitments.push(commitment);
  }

  const nodes: Node[] = [];
  const communityLayouts = personGroups.map((person, index) => {
    const communityX = index * (COMMUNITY_WIDTH + COMMUNITY_GAP);
    const exclusiveTasks = exclusiveByPerson.get(person.id) ?? [];
    const communityHeight = Math.max(
      220,
      PERSON_HEAD_OFFSET + exclusiveTasks.length * TASK_ROW_GAP + 120,
    );
    return { person, communityX, communityHeight, exclusiveTasks };
  });

  for (const layout of communityLayouts) {
    const colors = personColors.get(layout.person.id);
    nodes.push({
      id: `community-bg:${layout.person.id}`,
      type: "default",
      position: { x: layout.communityX, y: 0 },
      zIndex: 0,
      draggable: false,
      selectable: false,
      data: {
        label: (
          <div className="graph-community-header">
            <span
              className="graph-community-header__dot"
              style={{ background: colors?.border ?? "#94a3b8" }}
            />
            <span className="graph-community-header__title">{layout.person.label}</span>
          </div>
        ),
      },
      style: {
        width: COMMUNITY_WIDTH,
        height: layout.communityHeight,
        background: colors?.background ?? "#f8fafc",
        border: `2px dashed ${colors?.border ?? "#e2e8f0"}`,
        borderRadius: 24,
        padding: "12px 16px",
      },
    });

    const personX = layout.communityX + (COMMUNITY_WIDTH - 200) / 2;
    nodes.push(
      buildPersonHeadNode(
        layout.person,
        { x: personX, y: PERSON_HEAD_OFFSET },
        personColors,
      ),
    );

    layout.exclusiveTasks.forEach((task, taskIndex) => {
      nodes.push(
        buildCommitmentNode(
          task,
          {
            x: layout.communityX + (COMMUNITY_WIDTH - TASK_WIDTH) / 2,
            y: PERSON_HEAD_OFFSET + 88 + taskIndex * TASK_ROW_GAP,
          },
          TASK_WIDTH,
        ),
      );
    });
  }

  if (sharedCommitments.length > 0 && communityLayouts.length > 0) {
    const sharedRowY =
      Math.max(...communityLayouts.map((layout) => layout.communityHeight)) + 48;

    sharedCommitments.forEach((commitment, index) => {
      const connected = getCommitmentPersonGroups(commitment.id, visualEdges, personGroupIds);
      const communityXs = connected
        .map((personId) => communityLayouts.find((layout) => layout.person.id === personId)?.communityX)
        .filter((value): value is number => value !== undefined);

      const minX = Math.min(...communityXs);
      const maxX = Math.max(...communityXs);
      const centerX = minX + (maxX + COMMUNITY_WIDTH - minX - TASK_WIDTH) / 2;

      nodes.push(
        buildCommitmentNode(
          commitment,
          { x: centerX, y: sharedRowY + index * TASK_ROW_GAP },
          TASK_WIDTH,
        ),
      );
    });
  }

  return nodes;
}

function layoutIndividualNodes(
  personGroups: VisualPersonGroup[],
  commitmentGroups: VisualCommitmentGroup[],
  personColors: Map<string, PersonColorScheme>,
): Node[] {
  const personColumnX = 24;
  const commitmentColumnX = 320;
  const rowGap = 68;

  const personNodes: Node[] = personGroups.map((person, index) =>
    buildPersonHeadNode(person, { x: personColumnX, y: index * rowGap + 16 }, personColors),
  );

  const commitmentNodes: Node[] = commitmentGroups.map((commitment, index) =>
    buildCommitmentNode(
      commitment,
      { x: commitmentColumnX, y: index * rowGap + 16 },
      280,
    ),
  );

  return [...personNodes, ...commitmentNodes];
}

function layoutNodes(
  personGroups: VisualPersonGroup[],
  commitmentGroups: VisualCommitmentGroup[],
  visualEdges: GraphEdge[],
  personColors: Map<string, PersonColorScheme>,
  layoutMode: GraphViewMode,
): Node[] {
  if (layoutMode === "team") {
    return layoutTeamCommunityNodes(
      personGroups,
      commitmentGroups,
      visualEdges,
      personColors,
    );
  }

  return layoutIndividualNodes(personGroups, commitmentGroups, personColors);
}

function toFlowEdges(
  graphEdges: GraphEdge[],
  personColors: Map<string, PersonColorScheme>,
): Edge[] {
  return graphEdges.map((edge) => {
    const personColor = personColors.get(edge.source);
    const stroke = personColor?.edge ?? "#94a3b8";
    const isBlocked = edge.type === "blocked_by";

    return {
      id: edge.id,
      source: edge.source,
      target: edge.target,
      type: "default",
      animated: false,
      style: {
        stroke,
        strokeWidth: isBlocked ? 2 : 2.5,
        strokeDasharray: isBlocked ? "6 4" : undefined,
      },
    };
  });
}

function GraphViewTabs({
  viewMode,
  onViewModeChange,
}: {
  viewMode: GraphViewMode;
  onViewModeChange: (mode: GraphViewMode) => void;
}): JSX.Element {
  return (
    <div className="graph-tabs">
      <button
        type="button"
        className={`graph-tab${viewMode === "team" ? " graph-tab--active" : ""}`}
        onClick={() => onViewModeChange("team")}
      >
        Team workload
      </button>
      <button
        type="button"
        className={`graph-tab${viewMode === "individual" ? " graph-tab--active" : ""}`}
        onClick={() => onViewModeChange("individual")}
      >
        Individual workload
      </button>
    </div>
  );
}

function PeopleSummaryBar({
  summaries,
  personColors,
  clickable,
  selectedPersonId,
  onSelectPerson,
}: {
  summaries: PersonSummary[];
  personColors: Map<string, PersonColorScheme>;
  clickable?: boolean;
  selectedPersonId?: string | null;
  onSelectPerson?: (personGroupId: string) => void;
}): JSX.Element {
  if (summaries.length === 0) {
    return (
      <div className="graph-summary">
        <p className="empty-state" style={{ padding: 0 }}>
          No assigned owners yet.
        </p>
      </div>
    );
  }

  return (
    <div className="graph-summary">
      <div className="graph-summary__title">
        {clickable ? "Select a person" : "Team workload"}
      </div>
      <div className="graph-summary__list">
        {summaries.map((person) => {
          const colors = personColors.get(person.id) ?? personColors.get(normalizeKey(person.label));
          const isActive = clickable && selectedPersonId === person.id;
          const className = [
            "graph-summary__item",
            clickable ? "graph-summary__item--clickable" : "",
            isActive ? "graph-summary__item--active" : "",
          ]
            .filter(Boolean)
            .join(" ");
          const style = {
            background: colors?.summaryBackground ?? "#fff",
            borderColor: colors?.border ?? "#e2e8f0",
          };

          if (clickable) {
            return (
              <button
                key={person.id}
                type="button"
                className={className}
                style={style}
                onClick={() => onSelectPerson?.(person.id)}
              >
                <span
                  className="graph-summary__dot"
                  style={{ background: colors?.border ?? "#94a3b8" }}
                />
                <span className="graph-summary__name">{person.label}</span>
                <span className="graph-summary__count">
                  {person.taskCount} {person.taskCount === 1 ? "task" : "tasks"}
                </span>
              </button>
            );
          }

          return (
            <div key={person.id} className={className} style={style}>
              <span
                className="graph-summary__dot"
                style={{ background: colors?.border ?? "#94a3b8" }}
              />
              <span className="graph-summary__name">{person.label}</span>
              <span className="graph-summary__count">
                {person.taskCount} {person.taskCount === 1 ? "task" : "tasks"}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function CommitmentGraph({
  nodes,
  edges,
  onCommitmentSelect,
  height = 640,
}: CommitmentGraphProps): JSX.Element {
  const [viewMode, setViewMode] = useState<GraphViewMode>("team");
  const [selectedPersonGroupId, setSelectedPersonGroupId] = useState<string | null>(null);

  const { personGroups, commitmentGroups, visualEdges, personSummaries } = useMemo(
    () => buildVisualGroups(nodes, edges),
    [nodes, edges],
  );

  const personColors = useMemo(
    () => buildPersonColorMap(personGroups),
    [personGroups],
  );

  useEffect(() => {
    if (personGroups.length === 0) {
      setSelectedPersonGroupId(null);
      return;
    }
    if (
      selectedPersonGroupId === null
      || !personGroups.some((person) => person.id === selectedPersonGroupId)
    ) {
      setSelectedPersonGroupId(personGroups[0].id);
    }
  }, [personGroups, selectedPersonGroupId]);

  const displayedGraph = useMemo(() => {
    if (viewMode === "team" || selectedPersonGroupId === null) {
      return { personGroups, commitmentGroups, visualEdges };
    }
    return filterForIndividualView(
      selectedPersonGroupId,
      personGroups,
      commitmentGroups,
      visualEdges,
    );
  }, [
    viewMode,
    selectedPersonGroupId,
    personGroups,
    commitmentGroups,
    visualEdges,
  ]);

  const initialNodes = useMemo(
    () =>
      layoutNodes(
        displayedGraph.personGroups,
        displayedGraph.commitmentGroups,
        displayedGraph.visualEdges,
        personColors,
        viewMode,
      ),
    [displayedGraph, personColors, viewMode],
  );
  const initialEdges = useMemo(
    () => toFlowEdges(displayedGraph.visualEdges, personColors),
    [displayedGraph, personColors],
  );

  const [flowNodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [flowEdges, setEdges, onEdgesChange] = useEdgesState(initialEdges);

  useEffect(() => {
    setNodes(initialNodes);
    setEdges(initialEdges);
  }, [initialNodes, initialEdges, setNodes, setEdges]);

  const onInit = useCallback((instance: ReactFlowInstance) => {
    instance.fitView({ padding: 0.2 });
  }, []);

  const handleViewModeChange = useCallback((mode: GraphViewMode) => {
    setViewMode(mode);
  }, []);

  const onNodeClick: NodeMouseHandler = useCallback(
    (_event, node) => {
      const primaryId = node.data?.primaryCommitmentId as string | undefined;
      if (primaryId) {
        onCommitmentSelect(primaryId);
        return;
      }

      const commitmentId = commitmentIdFromNodeId(node.id);
      if (commitmentId) {
        onCommitmentSelect(commitmentId);
      }
    },
    [onCommitmentSelect],
  );

  if (nodes.length === 0) {
    return (
      <div className="card" style={{ height, display: "flex", alignItems: "center", justifyContent: "center" }}>
        <p className="empty-state">No commitments in graph yet. Upload a VTT to get started.</p>
      </div>
    );
  }

  const graphHeight = Math.max(
    viewMode === "team" ? 520 : 360,
    height - 160,
  );
  const reactFlowKey = `${viewMode}-${selectedPersonGroupId ?? "team"}`;
  const selectedPerson = personGroups.find((person) => person.id === selectedPersonGroupId);

  return (
    <div className="card graph-card" style={{ padding: 0, overflow: "hidden" }}>
      <GraphViewTabs viewMode={viewMode} onViewModeChange={handleViewModeChange} />
      {viewMode === "team" ? (
        <PeopleSummaryBar summaries={personSummaries} personColors={personColors} />
      ) : (
        <PeopleSummaryBar
          summaries={personSummaries}
          personColors={personColors}
          clickable
          selectedPersonId={selectedPersonGroupId}
          onSelectPerson={setSelectedPersonGroupId}
        />
      )}
      <div style={{ height: graphHeight }}>
        {displayedGraph.commitmentGroups.length === 0 ? (
          <div style={{ height: "100%", display: "flex", alignItems: "center", justifyContent: "center" }}>
            <p className="empty-state">
              {viewMode === "individual" && selectedPerson
                ? `${selectedPerson.label} has no assigned commitments yet.`
                : "No assigned commitments yet. Resolve pending identities to populate the graph."}
            </p>
          </div>
        ) : (
          <ReactFlow
            key={reactFlowKey}
            nodes={flowNodes}
            edges={flowEdges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onInit={onInit}
            onNodeClick={onNodeClick}
            nodesDraggable
            nodesConnectable={false}
            elementsSelectable
            proOptions={{ hideAttribution: true }}
          >
            <Background gap={20} color="#f1f5f9" />
            <Controls showInteractive={false} />
          </ReactFlow>
        )}
      </div>
    </div>
  );
}

export function useCommitmentGraphData(): {
  nodes: GraphNode[];
  edges: GraphEdge[];
  loading: boolean;
  error: string | null;
  refresh: () => void;
} {
  const [nodes, setNodes] = useState<GraphNode[]>([]);
  const [edges, setEdges] = useState<GraphEdge[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    setLoading(true);
    setError(null);
    api
      .getGraph()
      .then((data) => {
        setNodes(data.nodes);
        setEdges(data.edges);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return { nodes, edges, loading, error, refresh };
}
