import { memo } from "react";
export const Value = memo(function Value({
  name,
  value,
  color,
  unit,
}: {
  name: string;
  value: string;
  color: string;
  unit: string;
}) {
  return (
    <svg
      width="100%"
      height="100%"
      viewBox="0 0 150 56"
      preserveAspectRatio="none"
    >
      <rect
        x="1"
        y="1"
        width="148"
        height="54"
        rx="4"
        fill="#151e27"
        stroke="#3a4b59"
      />
      <text x="12" y="19" fill="#b4c3d3" fontSize="12">
        {name}
      </text>
      <text
        x="12"
        y="43"
        fill={color}
        fontSize="20"
        fontWeight="500"
        fontFamily="IBM Plex Mono, monospace"
      >
        {value}
        <tspan fill="#acbdcb" fontSize="13">
          {" "}
          {unit}
        </tspan>
      </text>
    </svg>
  );
});
