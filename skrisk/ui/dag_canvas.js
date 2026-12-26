export default {
  template: `
    <div class="skrisk-dag" role="region" aria-label="Model DAG preview">
      <div class="skrisk-dag-legend" aria-hidden="true">
        <span class="skrisk-dag-chip node-input">Input</span>
        <span class="skrisk-dag-chip node-distribution">Distribution</span>
        <span class="skrisk-dag-chip node-formula">Formula</span>
        <span class="skrisk-dag-chip node-operation">Operation</span>
        <span class="skrisk-dag-chip node-output">Output</span>
        <span class="skrisk-dag-chip node-missing">Missing</span>
        <span class="skrisk-dag-hint">Read-only auto-layout · click or focus + Enter/Space to edit</span>
      </div>
      <div class="skrisk-dag-scroll">
        <svg
          class="skrisk-dag-svg"
          :viewBox="viewBox"
          role="img"
          :aria-label="ariaLabel"
          preserveAspectRatio="xMidYMid meet"
        >
          <defs>
            <marker id="skrisk-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" fill="#64748b" />
            </marker>
            <marker id="skrisk-arrow-error" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" fill="#dc2626" />
            </marker>
          </defs>
          <g class="skrisk-dag-edges">
            <g v-for="edge in edges" :key="edge.id" class="skrisk-dag-edge" :class="edgeClass(edge)">
              <path
                :d="edgePath(edge)"
                fill="none"
                class="skrisk-dag-edge-path"
                :marker-end="markerUrl(edge)"
              />
              <text
                v-if="edge.label"
                :x="edgeLabelX(edge)"
                :y="edgeLabelY(edge)"
                text-anchor="middle"
                class="skrisk-dag-edge-label"
              >{{ edge.label }}</text>
            </g>
          </g>
          <g class="skrisk-dag-nodes">
            <g
              v-for="node in graphNodes"
              :key="node.id"
              class="skrisk-dag-node"
              :class="nodeClass(node)"
              :transform="nodeTransform(node)"
              tabindex="0"
              role="button"
              :aria-label="nodeAria(node)"
              @click="select(node)"
              @keydown.enter.prevent="select(node)"
              @keydown.space.prevent="select(node)"
            >
              <title>{{ node.name }}</title>
              <path class="skrisk-dag-node-box" :d="nodeShapePath(node)" />
              <text x="22" y="26" class="skrisk-dag-node-name">{{ truncate(node.name, 30) }}</text>
              <text x="22" y="45" class="skrisk-dag-node-type">{{ truncate(nodeTypeLine(node), 42) }}</text>
              <text
                v-for="(line, index) in nodeSummaryLines(node)"
                :key="index"
                x="22"
                :y="64 + index * 15"
                class="skrisk-dag-node-summary"
              >{{ truncate(line, 40) }}</text>
              <text
                v-if="badgeLabels(node).length"
                x="22"
                :y="nodeHeight(node) - 11"
                class="skrisk-dag-node-badges"
              >{{ badgeLabels(node).join(' · ') }}</text>
              <circle v-if="node.has_error" :cx="nodeWidth(node) - 16" cy="16" r="7" class="skrisk-dag-node-badge error" />
              <text v-if="node.has_error" :x="nodeWidth(node) - 16" y="20" text-anchor="middle" class="skrisk-dag-badge-text">!</text>
              <circle v-else-if="node.has_warning" :cx="nodeWidth(node) - 16" cy="16" r="7" class="skrisk-dag-node-badge warning" />
              <text v-if="node.has_warning && !node.has_error" :x="nodeWidth(node) - 16" y="20" text-anchor="middle" class="skrisk-dag-badge-text">!</text>
            </g>
          </g>
        </svg>
      </div>
      <div v-if="graphNodes.length === 0" class="skrisk-dag-empty">
        No nodes in the current model. Add an input, distribution, formula or output to begin.
      </div>
    </div>
  `,
  props: {
    graph: {
      type: Object,
      default: () => ({ nodes: [], edges: [], width: 600, height: 300 }),
    },
    selectedNode: {
      type: String,
      default: "",
    },
  },
  computed: {
    graphNodes() {
      const nodes = this.graph && Array.isArray(this.graph.nodes) ? this.graph.nodes : [];
      const width = Math.max(600, Number(this.graph && this.graph.width) || 600);
      const height = Math.max(300, Number(this.graph && this.graph.height) || 300);
      return nodes.map((node) => ({
        ...node,
        x: Number.isFinite(Number(node.x)) ? Number(node.x) : 0,
        y: Number.isFinite(Number(node.y)) ? Number(node.y) : 0,
        width: Number.isFinite(Number(node.width)) && Number(node.width) > 0 ? Number(node.width) : 288,
        height: Number.isFinite(Number(node.height)) && Number(node.height) > 0 ? Number(node.height) : 120,
        _canvasWidth: width,
        _canvasHeight: height,
      }));
    },
    edges() {
      return this.graph && Array.isArray(this.graph.edges) ? this.graph.edges : [];
    },
    nodeById() {
      const lookup = {};
      for (const node of this.graphNodes) {
        lookup[node.id] = node;
      }
      return lookup;
    },
    viewBox() {
      const width = Math.max(600, Number(this.graph && this.graph.width) || 600);
      const height = Math.max(300, Number(this.graph && this.graph.height) || 300);
      return `0 0 ${width} ${height}`;
    },
    ariaLabel() {
      const nodeCount = this.graphNodes.length;
      const edgeCount = this.edges.length;
      const errors = Number((this.graph && this.graph.error_count) || 0);
      const cycle = this.graph && this.graph.has_cycle ? ', cycle detected' : '';
      return `Model DAG with ${nodeCount} nodes, ${edgeCount} edges, ${errors} validation errors${cycle}`;
    },
  },
  methods: {
    truncate(value, limit) {
      const text = String(value || "");
      return text.length > limit ? `${text.slice(0, limit - 1)}…` : text;
    },
    nodeWidth(node) {
      return Number(node.width) > 0 ? Number(node.width) : 288;
    },
    nodeHeight(node) {
      return Number(node.height) > 0 ? Number(node.height) : 120;
    },
    nodeLabel(node) {
      const labels = {
        input: "Input",
        distribution: "Distribution",
        formula: "Formula",
        operation: "Operation",
        output: "Output",
        missing: "Missing reference",
      };
      return labels[node.node_type] || String(node.node_type || "Node");
    },
    nodeTypeLine(node) {
      let line = this.nodeLabel(node).toUpperCase();
      if (node.unit) {
        line += ` · ${node.unit}`;
      }
      return line;
    },
    nodeSummaryLines(node) {
      if (!node.summary) {
        return node.description ? [String(node.description)] : [];
      }
      const text = String(node.summary);
      if (text.length <= 40) {
        return [text];
      }
      const lines = [];
      let start = 0;
      while (start < text.length && lines.length < 2) {
        lines.push(text.slice(start, start + 40));
        start += 40;
      }
      if (start < text.length && lines.length === 2) {
        lines[1] = `${lines[1].slice(0, 39)}…`;
      }
      return lines;
    },
    badgeLabels(node) {
      const badges = [];
      if (node.rowwise) {
        badges.push("rowwise");
      }
      if (node.is_output || node.node_type === "output") {
        badges.push("output");
      }
      if (node.has_error) {
        badges.push("error");
      }
      if (node.has_warning) {
        badges.push("warning");
      }
      return badges;
    },
    roundedRectPath(width, height, radius) {
      const r = Math.min(radius, width / 2, height / 2);
      return `M ${r} 0 H ${width - r} Q ${width} 0 ${width} ${r} V ${height - r} Q ${width} ${height} ${width - r} ${height} H ${r} Q 0 ${height} 0 ${height - r} V ${r} Q 0 0 ${r} 0 Z`;
    },
    nodeShapePath(node) {
      const w = this.nodeWidth(node);
      const h = this.nodeHeight(node);
      if (node.node_type === "distribution") {
        return `M 24 0 L ${w - 24} 0 L ${w} ${h / 2} L ${w - 24} ${h} L 24 ${h} L 0 ${h / 2} Z`;
      }
      if (node.node_type === "formula") {
        return `M 16 0 L ${w} 0 L ${w - 16} ${h} L 0 ${h} Z`;
      }
      if (node.node_type === "output") {
        return this.roundedRectPath(w, h, h / 2);
      }
      if (node.node_type === "operation") {
        return this.roundedRectPath(w, h, 14);
      }
      if (node.node_type === "missing") {
        return this.roundedRectPath(w, h, 10);
      }
      return this.roundedRectPath(w, h, 4);
    },
    nodeClass(node) {
      return {
        "node-input": node.node_type === "input",
        "node-distribution": node.node_type === "distribution",
        "node-formula": node.node_type === "formula",
        "node-operation": node.node_type === "operation",
        "node-output": node.node_type === "output",
        "node-missing": node.node_type === "missing",
        "has-error": Boolean(node.has_error),
        "has-warning": Boolean(node.has_warning),
        "is-missing": Boolean(node.is_missing || node.node_type === "missing"),
        "is-selected": this.selectedNode === node.id,
      };
    },
    edgeClass(edge) {
      return {
        "edge-invalid": Boolean(edge.invalid),
        "edge-cycle": Boolean(edge.cycle),
      };
    },
    markerUrl(edge) {
      return edge && (edge.invalid || edge.cycle)
        ? "url(#skrisk-arrow-error)"
        : "url(#skrisk-arrow)";
    },
    nodeTransform(node) {
      return `translate(${node.x}, ${node.y})`;
    },
    nodeAria(node) {
      const selected = this.selectedNode === node.id ? ", selected" : "";
      const error = node.has_error ? ", has validation errors" : "";
      const warning = node.has_warning && !node.has_error ? ", has validation warnings" : "";
      const badges = this.badgeLabels(node);
      const badgeText = badges.length ? `, ${badges.join(", ")}` : "";
      return `${node.name}, ${this.nodeLabel(node)}${badgeText}${selected}${error}${warning}`;
    },
    select(node) {
      this.$emit("selectNode", { name: node.id });
    },
    sourcePoint(edge) {
      return this.nodeById[edge.source] || null;
    },
    targetPoint(edge) {
      return this.nodeById[edge.target] || null;
    },
    edgePath(edge) {
      if (edge && typeof edge.path === "string" && edge.path.length > 0) {
        return edge.path;
      }
      const source = this.sourcePoint(edge);
      const target = this.targetPoint(edge);
      if (!source || !target) {
        return "M 0 0 L 0 0";
      }
      const sourceWidth = this.nodeWidth(source);
      const sourceHeight = this.nodeHeight(source);
      const targetWidth = this.nodeWidth(target);
      const targetHeight = this.nodeHeight(target);
      if (source.id === target.id) {
        const cx = source.x + sourceWidth / 2;
        const top = source.y;
        return `M ${cx - 20} ${top} C ${cx - 20} ${top - 54}, ${cx + 70} ${top - 54}, ${cx + 60} ${top - 4}`;
      }
      const sx = source.x + sourceWidth;
      const sy = source.y + sourceHeight / 2;
      const tx = target.x;
      const ty = target.y + targetHeight / 2;
      const span = Math.max(48, Math.abs(tx - sx) * 0.45);
      return `M ${sx} ${sy} C ${sx + span} ${sy}, ${tx - span} ${ty}, ${tx} ${ty}`;
    },
    edgeLabelX(edge) {
      if (edge && Number.isFinite(Number(edge.label_x)) && Number(edge.label_x) !== 0) {
        return Number(edge.label_x);
      }
      const source = this.sourcePoint(edge);
      const target = this.targetPoint(edge);
      if (!source || !target) {
        return 0;
      }
      if (source.id === target.id) {
        return source.x + this.nodeWidth(source) / 2;
      }
      return (source.x + this.nodeWidth(source) + target.x) / 2;
    },
    edgeLabelY(edge) {
      if (edge && Number.isFinite(Number(edge.label_y)) && Number(edge.label_y) !== 0) {
        return Number(edge.label_y);
      }
      const source = this.sourcePoint(edge);
      const target = this.targetPoint(edge);
      if (!source || !target) {
        return 0;
      }
      if (source.id === target.id) {
        return source.y - 30;
      }
      return (source.y + this.nodeHeight(source) / 2 + target.y + this.nodeHeight(target) / 2) / 2 - 8;
    },
  },
};
