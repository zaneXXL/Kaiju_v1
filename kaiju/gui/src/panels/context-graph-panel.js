import { forceCenter, forceLink, forceManyBody, forceSimulation } from "d3-force";
import { escapeHtml, getReport, panelHeader, readField } from "./panel-kit.js";

const NODE_COLORS = {
  material: "#4a9eff",
  design: "#20d881",
  sim_result: "#ffb347",
  constraint: "#ff5d73",
  mfg_profile: "#9b8cff",
  user_intent: "#56d7ff",
  design_variant: "#35c8a8",
  component: "#86a6c8",
  unknown: "#64748b"
};

function normalizeGraph(report) {
  const graph = report?.graph || report?.result || report || {};
  return {
    nodes: Array.isArray(graph.nodes) ? graph.nodes : [],
    edges: Array.isArray(graph.edges) ? graph.edges : [],
    rootId: graph.root_id || graph.rootId || ""
  };
}

function nodeLabel(node) {
  return node?.data?.label || node?.data?.key || node?.id || "node";
}

function parseConstraintNumber(value) {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : undefined;
}

export function createContextGraphPanel(container, callbacks = {}) {
  let simulation = null;
  let selectedNode = null;
  let lastGraph = { nodes: [], edges: [], rootId: "" };
  let lastSignature = "";
  const activeTypes = new Set(Object.keys(NODE_COLORS));

  container.innerHTML = `
    ${panelHeader("Context Graph", "Knowledge Graph -> Power Graph")}
    <div class="context-graph-shell">
      <section class="context-graph-controls">
        <label class="form-field context-query">
          <span>Graph Query</span>
          <input name="query" value='FIND materials WHERE yield > 800' />
        </label>
        <button type="button" class="action-button" data-role="query">Run Query</button>
        <button type="button" class="ghost-button" data-role="visualize">Visualize</button>
        <button type="button" class="ghost-button" data-role="auto-learn" aria-pressed="true">Auto Learn</button>
        <label class="form-field context-depth">
          <span>Depth</span>
          <input name="depth" type="range" min="1" max="5" value="2" />
        </label>
        <label class="form-field">
          <span>Root ID</span>
          <input name="rootId" placeholder="design:shape_001" />
        </label>
      </section>

      <section class="context-graph-grid">
        <div class="context-graph-stage">
          <svg data-role="graph" viewBox="0 0 960 520" preserveAspectRatio="xMidYMid meet"></svg>
        </div>
        <aside class="context-graph-detail" data-role="detail">
          <strong>Select a node</strong>
          <p>Click any graph node to inspect its properties and relationships.</p>
        </aside>
      </section>

      <section class="context-graph-tools">
        <div class="context-filter-row">
          ${Object.keys(NODE_COLORS).map((type) => `
            <label>
              <input type="checkbox" data-node-type="${escapeHtml(type)}" checked />
              <span style="--node-color:${NODE_COLORS[type]}">${escapeHtml(type.replaceAll("_", " "))}</span>
            </label>
          `).join("")}
        </div>

        <div class="context-suggest-card">
          <strong>Suggest Material</strong>
          <input name="densityMax" type="number" step="0.1" placeholder="max density g/cm3" />
          <input name="yieldMin" type="number" step="10" placeholder="min yield MPa" />
          <input name="costMax" type="number" step="0.01" placeholder="max cost/cm3" />
          <button type="button" class="action-button" data-role="suggest">Suggest</button>
        </div>

        <div class="context-add-card">
          <strong>Add Node</strong>
          <select name="nodeType">
            <option value="user_intent">User Intent</option>
            <option value="constraint">Constraint</option>
            <option value="design_variant">Design Variant</option>
            <option value="mfg_profile">Manufacturing Profile</option>
          </select>
          <input name="nodeLabel" placeholder="Node label" />
          <input name="nodeTags" placeholder="tags: thermal, bracket" />
          <button type="button" class="ghost-button" data-role="add-node">Add</button>
        </div>
      </section>
    </div>
  `;

  const svg = container.querySelector("[data-role='graph']");
  const detail = container.querySelector("[data-role='detail']");

  function setDetail(node) {
    selectedNode = node;
    if (!node) {
      detail.innerHTML = `<strong>Select a node</strong><p>Click any graph node to inspect its properties and relationships.</p>`;
      return;
    }
    detail.innerHTML = `
      <span class="panel-eyebrow">${escapeHtml(node.node_type || "node")}</span>
      <strong>${escapeHtml(nodeLabel(node))}</strong>
      <p>${escapeHtml(node.id)}</p>
      <dl>
        ${Object.entries(node.data || {}).slice(0, 12).map(([key, value]) => `
          <dt>${escapeHtml(key)}</dt>
          <dd>${escapeHtml(typeof value === "object" ? JSON.stringify(value).slice(0, 160) : value)}</dd>
        `).join("")}
      </dl>
    `;
  }

  function renderGraph(sourceGraph) {
    const filteredNodes = sourceGraph.nodes.filter((node) => activeTypes.has(node.node_type || "unknown"));
    const nodeIds = new Set(filteredNodes.map((node) => node.id));
    const filteredEdges = sourceGraph.edges.filter((edge) => nodeIds.has(edge.source_id) && nodeIds.has(edge.target_id));
    const nodes = filteredNodes.map((node) => ({ ...node }));
    const edges = filteredEdges.map((edge) => ({ ...edge, source: edge.source_id, target: edge.target_id }));
    svg.innerHTML = "";
    if (simulation) simulation.stop();

    if (!nodes.length) {
      svg.innerHTML = `<text x="480" y="260" text-anchor="middle" class="context-empty-text">No graph data yet. Run a query or click Visualize.</text>`;
      setDetail(null);
      return;
    }

    const linkLayer = document.createElementNS("http://www.w3.org/2000/svg", "g");
    const nodeLayer = document.createElementNS("http://www.w3.org/2000/svg", "g");
    const labelLayer = document.createElementNS("http://www.w3.org/2000/svg", "g");
    svg.append(linkLayer, nodeLayer, labelLayer);

    const links = edges.map((edge) => {
      const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      line.setAttribute("class", "context-edge");
      line.dataset.edgeType = edge.edge_type || "RELATED_TO";
      linkLayer.appendChild(line);
      return { edge, line };
    });

    const circles = nodes.map((node) => {
      const group = document.createElementNS("http://www.w3.org/2000/svg", "g");
      group.setAttribute("class", "context-node");
      group.dataset.nodeType = node.node_type || "unknown";
      const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      circle.setAttribute("r", node.id === sourceGraph.rootId ? "13" : "9");
      circle.setAttribute("fill", NODE_COLORS[node.node_type] || NODE_COLORS.unknown);
      const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
      text.setAttribute("class", "context-node-label");
      text.textContent = nodeLabel(node).slice(0, 26);
      group.append(circle);
      nodeLayer.appendChild(group);
      labelLayer.appendChild(text);
      group.addEventListener("click", () => setDetail(node));
      return { node, group, circle, text };
    });

    simulation = forceSimulation(nodes)
      .force("link", forceLink(edges).id((node) => node.id).distance((edge) => 70 + String(edge.edge_type || "").length * 2))
      .force("charge", forceManyBody().strength(-320))
      .force("center", forceCenter(480, 260))
      .alpha(0.95)
      .on("tick", () => {
        links.forEach(({ edge, line }) => {
          line.setAttribute("x1", edge.source.x);
          line.setAttribute("y1", edge.source.y);
          line.setAttribute("x2", edge.target.x);
          line.setAttribute("y2", edge.target.y);
        });
        circles.forEach(({ node, group, text }) => {
          group.setAttribute("transform", `translate(${node.x},${node.y})`);
          text.setAttribute("x", node.x + 13);
          text.setAttribute("y", node.y + 4);
        });
      });
  }

  container.querySelector("[data-role='query']").addEventListener("click", () => {
    callbacks.onQuery?.({ query: readField(container, "query") });
  });
  container.querySelector("[data-role='visualize']").addEventListener("click", () => {
    callbacks.onVisualize?.({ rootId: readField(container, "rootId"), depth: Number(readField(container, "depth") || 2) });
  });
  container.querySelector("[data-role='suggest']").addEventListener("click", () => {
    callbacks.onSuggest?.({
      constraints: {
        density_max: parseConstraintNumber(readField(container, "densityMax")),
        yield_min: parseConstraintNumber(readField(container, "yieldMin")),
        cost_max: parseConstraintNumber(readField(container, "costMax"))
      }
    });
  });
  container.querySelector("[data-role='add-node']").addEventListener("click", () => {
    callbacks.onAddNode?.({
      nodeType: readField(container, "nodeType") || "user_intent",
      label: readField(container, "nodeLabel") || "Manual Context Node",
      tags: readField(container, "nodeTags")
    });
  });
  container.querySelector("[data-role='auto-learn']").addEventListener("click", (event) => {
    const button = event.currentTarget;
    const enabled = button.getAttribute("aria-pressed") !== "true";
    button.setAttribute("aria-pressed", String(enabled));
    callbacks.onAutoLearn?.(enabled);
  });
  container.querySelector("input[name='query']").addEventListener("keydown", (event) => {
    if (event.key === "Enter") callbacks.onQuery?.({ query: readField(container, "query") });
  });
  container.querySelectorAll("[data-node-type]").forEach((input) => {
    input.addEventListener("change", () => {
      if (input.checked) activeTypes.add(input.dataset.nodeType);
      else activeTypes.delete(input.dataset.nodeType);
      renderGraph(lastGraph);
    });
  });

  return {
    update(state) {
      const visualization = getReport(state, "contextGraphVisualization");
      const result = getReport(state, "contextGraphResult");
      const suggestions = getReport(state, "contextGraphSuggestions");
      const candidates = [visualization, result, suggestions].map(normalizeGraph);
      lastGraph = candidates.find((graph) => graph.nodes.length > 0) || candidates[0];
      const signature = JSON.stringify({
        nodes: lastGraph.nodes.map((node) => [node.id, node.node_type, node.data?.label]),
        edges: lastGraph.edges.map((edge) => [edge.source_id, edge.target_id, edge.edge_type]),
        filters: [...activeTypes].sort(),
      });
      if (signature === lastSignature) return;
      lastSignature = signature;
      renderGraph(lastGraph);
      if (selectedNode) {
        const fresh = lastGraph.nodes.find((node) => node.id === selectedNode.id);
        if (fresh) setDetail(fresh);
      }
    }
  };
}
