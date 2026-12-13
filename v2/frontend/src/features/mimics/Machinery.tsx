const steel = "url(#steel)",
  side = "url(#side)",
  rim = "#becbd5",
  dark = "#263540",
  ink = "#0b1118";
export function Materials() {
  return (
    <defs>
      {Object.entries({
        steel: [
          "#4f6070",
          "#93a6b6",
          "#dce6ed",
          "#94a6b3",
          "#6e8090",
          "#3b4b59",
        ],
        side: [
          "#4b5f6c",
          "#9cafbe",
          "#cedce5",
          "#8c9dab",
          "#526474",
          "#35434f",
        ],
        blueMetal: ["#1c4966", "#41769a", "#78acc2", "#355f80", "#204c69"],
        liquid: ["#08618e", "#159bd0", "#29b8e7", "#098fc2", "#086392"],
        flame: ["#ff711c", "#ffc041", "#ff6417", "#f6450d"],
      }).map(([id, colors]) => (
        <linearGradient
          key={id}
          id={id}
          x2={id === "side" || id === "flame" ? 0 : 1}
          y2={id === "side" || id === "flame" ? 1 : 0}
        >
          {colors.map((c, i) => (
            <stop key={i} offset={i / (colors.length - 1)} stopColor={c} />
          ))}
        </linearGradient>
      ))}
      <pattern id="mesh" width={20} height={20} patternUnits="userSpaceOnUse">
        <circle cx={1} cy={1} r={1.05} fill="var(--mimic-grid, #34424f)" />
      </pattern>
    </defs>
  );
}
function Bolts({
  x,
  y,
  count,
  step = 15,
  vertical = false,
}: {
  x: number;
  y: number;
  count: number;
  step?: number;
  vertical?: boolean;
}) {
  return (
    <g>
      {Array.from({ length: count }, (_, i) => (
        <circle
          key={i}
          cx={x + (vertical ? 0 : i * step)}
          cy={y + (vertical ? i * step : 0)}
          r="2.1"
          fill={rim}
          stroke="#425568"
          strokeWidth="1"
        />
      ))}
    </g>
  );
}
type Props = {
  k: string;
  ratio: number;
  on: boolean;
  color: string;
  motion: boolean;
  label: string;
  value: string;
  ok: boolean;
};
export function Vessel({ k, ratio, value, on, motion, color, ok }: Props) {
  if (
    ["Horizontal tank", "Boiler drum", "Condensate tank", "Deaerator"].includes(
      k,
    )
  )
    return (
      <svg
        width="100%"
        height="100%"
        viewBox="0 0 220 64"
        preserveAspectRatio="none"
      >
        <path d="M45 45V60H70V45M150 45V60H175V45" fill={steel} stroke={dark} />
        <rect
          x="0"
          y="7"
          width="220"
          height="50"
          rx="25"
          stroke={rim}
          fill={side}
        />
        {[25, 185].map((x) => (
          <g key={x}>
            <rect
              x={x}
              y="4"
              width="10"
              height="56"
              rx="1"
              fill={side}
              stroke="#405263"
            />
            <Bolts x={x + 5} y={10} count={4} vertical />
          </g>
        ))}
        <rect
          x="47"
          y="17"
          width="126"
          height="30"
          fill="#162633"
          rx="4"
          stroke={rim}
        />
        <rect
          x="50"
          y="20"
          width={ok ? 120 * ratio : 0}
          height="24"
          fill={color}
          opacity=".34"
        />
        <text
          x="110"
          y="39"
          textAnchor="middle"
          fontSize="20"
          className="mono"
          fill="#e6f6ff"
        >
          {value}
        </text>
      </svg>
    );
  const h = 137 * ratio;
  return (
    <svg
      width="100%"
      height="100%"
      viewBox="0 0 164 218"
      preserveAspectRatio="none"
    >
      <path
        fill={steel}
        stroke={dark}
        d="M28 174H47V214H28ZM118 174H137V214H118Z"
      />
      <path d="M22 214h32M111 214h33" stroke={rim} strokeWidth="6" />
      <path
        d="M67 21V6H97V21M10 81H0V68H10M149 110H164V91H149"
        stroke={dark}
        fill={side}
      />
      <rect x="63" width="38" height="7" fill={side} rx="2" />
      <rect
        x="9"
        y="15"
        width="146"
        height="184"
        rx={k === "Storage tank" ? 7 : 36}
        stroke={rim}
        fill={steel}
      />
      <ellipse cx="82" cy="34" rx="71" ry="19" fill={side} stroke={rim} />
      <path
        d="M11 38Q80 62 153 38V170Q80 197 11 170Z"
        fill={steel}
        stroke={dark}
      />
      <rect
        x="20"
        y="48"
        width="124"
        height="133"
        rx="7"
        fill="#102534"
        stroke={rim}
        strokeWidth="3"
      />
      {ok && (
        <>
          <path
            d={`M24 ${178 - h}q27 -6 54 0t62 0V174Q140 177 136 177H27Q24 177 24 173Z`}
            fill="url(#liquid)"
          />
          <path
            d={`M24 ${178 - h}q27 -6 54 0t62 0`}
            fill="none"
            stroke="#86e8ff"
            strokeWidth="2"
          />
        </>
      )}
      <rect x="25" y="54" width="7" height="117" fill="#d2edff" opacity=".16" />
      {Array.from({ length: 11 }, (_, i) => (
        <path
          key={i}
          d={`M139 ${58 + i * 11}h-${i % 5 === 0 ? 16 : 8}`}
          stroke="#cbe6f3"
          strokeWidth="1.6"
        />
      ))}
      {[38, 179].map((y) => (
        <g key={y}>
          <rect
            x="5"
            width="154"
            height="9"
            y={y}
            fill={side}
            stroke="#556774"
            rx="2"
          />
          <Bolts x={14} y={y + 4} count={10} />
        </g>
      ))}
      {k === "Mixing vessel" && (
        <g>
          <path d="M82 12v133" stroke={rim} strokeWidth="6" />
          <path
            d="M42 132l80 18"
            stroke={dark}
            strokeWidth="10"
            className={on && motion ? "turn" : ""}
          />
        </g>
      )}
      <rect
        x="35"
        y="91"
        width="85"
        height="36"
        rx="4"
        fill="#0d1e2a"
        opacity=".86"
      />
      <text
        x="78"
        y="116"
        fontSize="21"
        textAnchor="middle"
        fill="#a8edff"
        className="mono"
      >
        {value}
      </text>
    </svg>
  );
}
export function Rotor({ k, on, color, motion }: Props) {
  const motor = k === "Electric motor" || k === "Compressor";
  return (
    <svg
      width="100%"
      height="100%"
      viewBox="0 0 100 94"
      preserveAspectRatio="none"
    >
      <path d="M26 67L14 85H85L74 67" fill={steel} stroke={rim} />
      <rect
        x="7"
        y="84"
        width="86"
        height="8"
        fill={side}
        stroke={dark}
        rx="2"
      />
      <rect x="0" y="38" width="100" height="19" fill={side} stroke={dark} />
      {[7, 87].map((x) => (
        <rect
          key={x}
          x={x}
          y="31"
          width="6"
          height="32"
          fill={side}
          stroke={dark}
        />
      ))}
      {motor ? (
        <>
          <rect x="12" y="11" width="76" height="66" rx="9" fill={side} />
          <path d="M32 15V4H65V15" fill={steel} />
          {[21, 30, 39, 48, 57, 66, 75].map((x) => (
            <path
              key={x}
              d={"M" + x + " 19v49"}
              stroke={dark}
              strokeWidth="3"
            />
          ))}
        </>
      ) : (
        <circle cx="50" cy="45" r="38" fill={steel} stroke={rim} />
      )}
      <circle
        cx="50"
        cy="45"
        r="31"
        fill="#15212a"
        stroke={dark}
        strokeWidth="4"
      />
      <circle
        cx="50"
        cy="45"
        r="28"
        fill={color}
        fillOpacity=".15"
        stroke={color}
        strokeWidth="3"
      />
      <g
        className={motion && on ? "turn" : ""}
        style={{ transformOrigin: "50px 45px" }}
      >
        {Array.from({ length: k === "Fan" ? 4 : 6 }, (_, i) => (
          <path
            key={i}
            transform={`rotate(${i * (k === "Fan" ? 90 : 60)} 50 45)`}
            d="M50 44Q39 39 40 27Q48 22 54 25Q46 30 50 44"
            fill={color}
          />
        ))}
      </g>
      <circle cx="50" cy="45" r="6" fill={steel} stroke={ink} />
    </svg>
  );
}
export function Valve({ k, on, color, ratio }: Props) {
  return (
    <svg
      width="100%"
      height="100%"
      viewBox="0 0 64 64"
      preserveAspectRatio="none"
    >
      <path d="M32 45V14" stroke={rim} strokeWidth="5" />
      {k === "Control valve" ? (
        <>
          <path d="M13 18Q13 -3 32 2Q51 0 51 18Z" fill={steel} stroke={rim} />
          <rect x="11" y="16" width="42" height="6" fill={side} />
        </>
      ) : (
        <rect x="13" y="5" width="38" height="8" fill={side} rx="4" />
      )}
      <path
        d="M4 27L60 59V27L4 59Z"
        fill={side}
        stroke="#1a2730"
        strokeWidth="2"
      />
      <path d="M4 27V59M60 27V59" stroke={rim} strokeWidth="5" />
      <circle
        cx="32"
        cy="43"
        r={k === "Ball valve" || k === "Globe valve" ? 13 : 8}
        fill={on ? color : dark}
        stroke={ink}
        strokeWidth="2"
      />
      <path
        d="M26 43H38"
        stroke="#102435"
        strokeWidth="3"
        transform={`rotate(${(1 - ratio) * 90} 32 43)`}
      />
      {k === "Non-return valve" && (
        <path d="M37 33V54" stroke={dark} strokeWidth="4" />
      )}
    </svg>
  );
}
export function Thermal({ k, on, motion, label, color }: Props) {
  if (k === "Steam header")
    return (
      <svg
        width="100%"
        height="100%"
        viewBox="0 0 60 310"
        preserveAspectRatio="none"
      >
        <rect
          x="9"
          y="3"
          width="42"
          height="304"
          rx="19"
          fill={steel}
          stroke={rim}
        />
        {[24, 127, 226, 278].map((y) => (
          <rect
            key={y}
            x="5"
            width="50"
            height="10"
            y={y}
            fill={side}
            stroke={dark}
            rx="1"
          />
        ))}
        <path
          d="M19 40V272"
          stroke="white"
          strokeOpacity=".36"
          strokeWidth="3"
        />
        {[56, 161, 266].map((y) => (
          <path
            key={y}
            d={`M47 ${y - 10}h10v20H47Z`}
            fill={side}
            stroke={dark}
          />
        ))}
      </svg>
    );
  if (k === "Steam boiler")
    return (
      <svg
        width="100%"
        height="100%"
        viewBox="0 0 234 208"
        preserveAspectRatio="none"
      >
        <path d="M32 166V204H62V166 M175 166V204H205V166" fill={steel} />
        <path d="M20 203h55m88 0h55" stroke={rim} strokeWidth="6" />
        <path d="M43 34V0H65V34M164 34V0H186V34" fill={steel} />
        <path d="M37 12H71M158 12H192" stroke={rim} strokeWidth="6" />
        <rect
          x="4"
          y="18"
          width="226"
          height="168"
          rx="20"
          fill={steel}
          stroke={rim}
          strokeWidth="2"
        />
        <rect
          x="13"
          y="25"
          width="208"
          height="153"
          rx="11"
          fill="url(#blueMetal)"
          stroke={dark}
          strokeWidth="3"
        />
        {Array.from({ length: 9 }, (_, i) => (
          <rect
            key={i}
            x={29 + i * 21}
            y="32"
            width="11"
            height="138"
            fill={steel}
            rx="5"
          />
        ))}
        <rect
          x="16"
          y="51"
          width="202"
          height="111"
          rx="10"
          fill={side}
          stroke={dark}
          strokeWidth="2"
        />
        <Bolts x={27} y={59} count={13} />
        <Bolts x={27} y={154} count={13} />
        <rect
          x="30"
          y="65"
          width="174"
          height="83"
          fill={dark}
          stroke={rim}
          rx="8"
        />
        <rect
          x="39"
          y="71"
          width="156"
          height="71"
          fill={on ? "#411e16" : "#101820"}
          rx="4"
        />
        <path
          d="M49 81H185M49 93H185M49 105H185M49 117H185M49 129H185"
          stroke="#a17553"
          opacity=".45"
          strokeWidth="3"
        />
        {on && (
          <g className={motion ? "fire" : ""}>
            <path
              d="M53 139Q41 127 54 101Q57 113 65 115Q86 105 77 80Q95 90 98 113Q114 102 115 66Q137 83 132 115Q144 108 150 88Q172 108 162 122Q175 116 178 98Q197 123 182 139Z"
              fill="url(#flame)"
            />
            <path
              d="M67 139Q64 129 74 117L83 129Q92 123 87 106Q103 111 105 130Q118 122 121 94Q139 114 129 134Q151 126 151 111L161 135L172 124L169 139"
              fill="#ffdd61"
            />
          </g>
        )}
        <path d="M0 88H18V123H0" fill={side} stroke={dark} />
        <rect
          x="22"
          y="166"
          width="190"
          height="15"
          rx="6"
          fill={side}
          stroke={dark}
        />
      </svg>
    );
  if (k === "Process consumer")
    return (
      <svg width="100%" height="100%" viewBox="0 0 174 86">
        <rect
          x="2"
          y="3"
          width="170"
          height="80"
          rx="6"
          stroke="#526271"
          fill="#1b2934"
          strokeWidth="1.7"
        />
        <rect
          x="15"
          y="16"
          width="42"
          height="54"
          rx="12"
          fill={steel}
          stroke={rim}
        />
        <path d="M12 27h48M12 58h48" stroke={dark} strokeWidth="4" />
        <path
          d="M21 44h8l5-8 6 16 5-8h6"
          stroke="#314555"
          strokeWidth="3"
          fill="none"
        />
        <text x="69" y="38" fill="#e3ecf5" fontWeight="600" fontSize="17">
          {label}
        </text>
        <circle cx="75" cy="56" r="4" fill={color} />
        <text x="86" y="61" fontSize="14" fill={color}>
          {on ? "Online" : "No flow"}
        </text>
      </svg>
    );
  return (
    <svg
      width="100%"
      height="100%"
      viewBox="0 0 140 100"
      preserveAspectRatio="none"
    >
      <path
        d={
          k === "Cooling tower"
            ? "M25 5H115Q100 44 132 93H8Q40 44 25 5Z"
            : "M18 12H122Q139 12 139 50T122 88H18Q1 88 1 50T18 12Z"
        }
        fill={steel}
        stroke={rim}
      />
      <path
        d="M18 31H107Q123 41 107 51H30Q14 61 30 71H124"
        fill="none"
        stroke={dark}
        strokeWidth="10"
      />
      <path
        d="M18 31H107Q123 41 107 51H30Q14 61 30 71H124"
        fill="none"
        stroke={color}
        strokeWidth="5"
      />
    </svg>
  );
}
