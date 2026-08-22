"use client";

import type { TaxonomySchemaOut } from "@/types";

const ROW_HEIGHT = 34;
const MAX_VALUES_SHOWN = 5;
const CLASSPATH_X = 90;
const CLASSPATH_WIDTH = 150;
const ATTR_X = 350;
const ATTR_WIDTH = 190;
const VALUE_X = 620;
const VALUE_WIDTH = 150;
const DIAGRAM_WIDTH = 780;

interface PositionedNode {
  x: number;
  y: number;
  label: string;
}

function truncate(s: string, max: number): string {
  return s.length > max ? `${s.slice(0, max - 1)}…` : s;
}

export function SchemaGraphDiagram({ schema }: { schema: TaxonomySchemaOut }) {
  const attributeNodes: PositionedNode[] = [];
  const valueNodes: Array<PositionedNode & { attrIndex: number }> = [];
  const moreNodes: Array<PositionedNode & { attrIndex: number }> = [];

  let cursor = 20;
  schema.attributes.forEach((attr, i) => {
    const shown = attr.allowed_values.slice(0, MAX_VALUES_SHOWN);
    const hidden = attr.allowed_values.length - shown.length;
    const rows = shown.length + (hidden > 0 ? 1 : 0) || 1;
    const groupTop = cursor;

    shown.forEach((val, vi) => {
      valueNodes.push({ x: VALUE_X, y: groupTop + vi * ROW_HEIGHT + ROW_HEIGHT / 2, label: val, attrIndex: i });
    });
    if (hidden > 0) {
      moreNodes.push({
        x: VALUE_X,
        y: groupTop + shown.length * ROW_HEIGHT + ROW_HEIGHT / 2,
        label: `+${hidden} more`,
        attrIndex: i,
      });
    }

    attributeNodes.push({ x: ATTR_X, y: groupTop + (rows * ROW_HEIGHT) / 2, label: attr.name });
    cursor += rows * ROW_HEIGHT;
  });

  const height = Math.max(cursor + 20, 120);
  const classpathY = height / 2;
  const classpathLabel = schema.classpath.split(" > ").pop() ?? schema.classpath;

  return (
    <div className="max-h-[560px] w-full overflow-auto rounded-xl border border-border bg-bg p-2">
      <svg
        viewBox={`0 0 ${DIAGRAM_WIDTH} ${height}`}
        width={DIAGRAM_WIDTH}
        height={height}
        className="block"
        role="img"
        aria-label={`Knowledge graph: ${schema.classpath} with ${schema.attributes.length} attributes`}
      >
        {attributeNodes.map((n, i) => (
          <line
            key={`e-cp-${i}`}
            x1={CLASSPATH_X + CLASSPATH_WIDTH / 2}
            y1={classpathY}
            x2={n.x - ATTR_WIDTH / 2}
            y2={n.y}
            className="stroke-border"
            strokeWidth={1.5}
          />
        ))}
        {valueNodes.map((n, i) => (
          <line
            key={`e-av-${i}`}
            x1={attributeNodes[n.attrIndex].x + ATTR_WIDTH / 2}
            y1={attributeNodes[n.attrIndex].y}
            x2={n.x - VALUE_WIDTH / 2}
            y2={n.y}
            className="stroke-border"
            strokeWidth={1.5}
          />
        ))}

        <g>
          <rect
            x={CLASSPATH_X - CLASSPATH_WIDTH / 2}
            y={classpathY - 24}
            width={CLASSPATH_WIDTH}
            height={48}
            rx={10}
            className="fill-brand"
          />
          <text
            x={CLASSPATH_X}
            y={classpathY}
            textAnchor="middle"
            dominantBaseline="middle"
            className="fill-white text-[11px] font-semibold"
          >
            {truncate(classpathLabel, 20)}
          </text>
        </g>

        {attributeNodes.map((n, i) => (
          <g key={`a-${i}`}>
            <rect
              x={n.x - ATTR_WIDTH / 2}
              y={n.y - 16}
              width={ATTR_WIDTH}
              height={32}
              rx={8}
              className="fill-brand-bg stroke-brand"
              strokeWidth={1}
            />
            <text x={n.x} y={n.y} textAnchor="middle" dominantBaseline="middle" className="fill-brand-text text-[11px] font-semibold">
              {truncate(n.label, 26)}
            </text>
          </g>
        ))}

        {valueNodes.map((n, i) => (
          <g key={`v-${i}`}>
            <rect
              x={n.x - VALUE_WIDTH / 2}
              y={n.y - 13}
              width={VALUE_WIDTH}
              height={26}
              rx={13}
              className="fill-status-approved-bg stroke-status-approved"
              strokeWidth={1}
            />
            <text x={n.x} y={n.y} textAnchor="middle" dominantBaseline="middle" className="fill-status-approved-text text-[10px] font-medium">
              {truncate(n.label, 18)}
            </text>
          </g>
        ))}

        {moreNodes.map((n, i) => (
          <text
            key={`m-${i}`}
            x={n.x}
            y={n.y}
            textAnchor="middle"
            dominantBaseline="middle"
            className="fill-text-faint text-[10px] italic"
          >
            {n.label}
          </text>
        ))}
      </svg>
    </div>
  );
}
