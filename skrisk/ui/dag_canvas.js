export default {
  template: `
    <div class="skrisk-dag" role="region" aria-label="Model DAG preview">
      <div class="skrisk-dag-legend" aria-hidden="true">
        <span class="skrisk-dag-chip node-input">Input</span>
        <span class="skrisk-dag-chip node-distribution">Distribution</span>
        <span class="skrisk-dag-chip node-formula">Formula</span>
        <span class="skrisk-dag-chip node-operation">Operation</span>
        <span class="skrisk-dag-chip node-output">Output</span>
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
              <rect width="176" height="56" rx="12" ry="12" class="skrisk-dag-node-box" />
              <rect width="8" height="56" rx="4" ry="4" class="skrisk-dag-node-accent" />
              <text x="20" y="23" class="skrisk-dag-node-name">{{ truncate(node.name, 21) }}</text>
              <text x="20" y="42" class="skrisk-dag-node-type">{{ nodeLabel(node) }}</text>
              <circle v-if="node.has_error" cx="162" cy="16" r="7" class="skrisk-dag-node-badge error" />
              <text v-if="node.has_error" x="162" y="20" text-anchor="middle" class="skrisk-dag-badge-text">!</text>
              <circle v-else-if="node.has_warning" cx="162" cy="16" r="7" class="skrisk-dag-node-badge warning" />
              <text v-if="node.has_warning && !node.has_error" x="162" y="20" text-anchor="middle" class="skrisk-dag-badge-text">!</text>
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
      return `${node.name}, ${this.nodeLabel(node)}${selected}${error}`;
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
      const source = this.sourcePoint(edge);
      const target = this.targetPoint(edge);
      if (!source || !target) {
        return "M 0 0 L 0 0";
      }
      const boxWidth = 176;
      const boxHeight = 56;
      if (source.id === target.id) {
        const cx = source.x + boxWidth / 2;
        const top = source.y;
        return `M ${cx - 20} ${top} C ${cx - 20} ${top - 54}, ${cx + 70} ${top - 54}, ${cx + 60} ${top - 4}`;
      }
      const sx = source.x + boxWidth;
      const sy = source.y + boxHeight / 2;
      const tx = target.x;
      const ty = target.y + boxHeight / 2;
      const span = Math.max(48, Math.abs(tx - sx) * 0.45);
      return `M ${sx} ${sy} C ${sx + span} ${sy}, ${tx - span} ${ty}, ${tx} ${ty}`;
    },
    edgeLabelX(edge) {
      const source = this.sourcePoint(edge);
      const target = this.targetPoint(edge);
      if (!source || !target) {
        return 0;
      }
      if (source.id === target.id) {
        return source.x + 88;
      }
      return (source.x + 176 + target.x) / 2;
    },
    edgeLabelY(edge) {
      const source = this.sourcePoint(edge);
      const target = this.targetPoint(edge);
      if (!source || !target) {
        return 0;
      }
      if (source.id === target.id) {
        return source.y - 30;
      }
      return (source.y + 28 + target.y + 28) / 2 - 8;
    },
  },
};
