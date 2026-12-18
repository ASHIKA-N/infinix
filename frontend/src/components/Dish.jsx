import { useState } from "react";
export default function Dish({ name, url }) {
  const [bad, set] = useState("");
  if (url && bad !== url)
    return (
      <img
        className="dish"
        src={url}
        alt={name}
        loading="lazy"
        referrerPolicy="no-referrer"
        onError={() => set(url)}
      />
    );
  const n = name.toLowerCase();
  const drink = /tea|juice|coffee|milk/.test(n);
  const golden = /samosa|dosa|roll/.test(n);
  const rice = /rice|meals|lunch/.test(n);
  return (
    <svg
      className="dish"
      role="img"
      aria-label={name + " illustration"}
      viewBox="0 0 300 180"
    >
      <ellipse
        cx="156"
        cy="105"
        rx="113"
        ry="66"
        fill="#4b3025"
        opacity=".13"
      />
      <ellipse cx="150" cy="94" rx="113" ry="69" fill="#c9b8a4" />
      <ellipse cx="150" cy="88" rx="113" ry="69" fill="#fffaf0" />
      <ellipse
        cx="150"
        cy="88"
        rx="96"
        ry="55"
        fill="#efe3cf"
        stroke="#d9c9ad"
        strokeWidth="2"
      />
      {drink ? (
        <g>
          <ellipse
            cx="213"
            cy="79"
            rx="28"
            ry="21"
            fill="none"
            stroke="#fffdf5"
            strokeWidth="12"
          />
          <path d="M81 58Q90 142 149 139Q204 139 215 58" fill="#af4f32" />
          <ellipse cx="148" cy="57" rx="68" ry="36" fill="#fff9e9" />
          <ellipse
            cx="148"
            cy="60"
            rx="61"
            ry="29"
            fill={
              n.includes("juice")
                ? "#eda431"
                : n.includes("tea")
                  ? "#b46c31"
                  : "#66321c"
            }
          />
          <path
            d="M113 62Q147 29 182 63Q151 96 124 62Q141 43 169 62"
            fill="none"
            stroke="#f2c98e"
            strokeWidth="5"
          />
        </g>
      ) : (
        <>
          {rice ? (
            <g>
              <ellipse cx="129" cy="92" rx="68" ry="45" fill="#d19a48" />
              <ellipse cx="129" cy="87" rx="68" ry="45" fill="#f9d47e" />
              {Array.from({ length: 104 }, (_, i) => (
                <ellipse
                  key={i}
                  cx={129 + 6 * Math.sqrt(i) * Math.cos(i * 2.4)}
                  cy={87 + 4 * Math.sqrt(i) * Math.sin(i * 2.4)}
                  rx={i % 4 ? 5 : 3}
                  ry="2.7"
                  fill={
                    ["#58804e", "#fff1c3", "#edaa38", "#fff4cc", "#cc5629"][
                      i % 5
                    ]
                  }
                />
              ))}
            </g>
          ) : golden ? (
            <g transform="rotate(-18 130 90)">
              {[0, 1, 2].map((i) => (
                <g
                  key={i}
                  transform={"translate(" + i * 7 + " " + i * 23 + ")"}
                >
                  <path
                    d="M65 53L172 39Q198 56 179 76L73 91Q54 80 65 53"
                    fill={i % 2 ? "#b95920" : "#d48227"}
                  />
                  <path d="M65 53L174 39L182 55L61 71" fill="#f5bb51" />
                  <path d="M78 58L157 48" stroke="#ffdc86" strokeWidth="5" />
                </g>
              ))}
            </g>
          ) : (
            <>
              {[
                [102, 71],
                [150, 62],
                [134, 108],
              ].map(([x, y]) => (
                <g key={x}>
                  <ellipse cx={x} cy={y + 6} rx="42" ry="28" fill="#c7b598" />
                  <ellipse cx={x} cy={y} rx="42" ry="28" fill="#fffdf2" />
                  <path
                    d={"M" + (x - 15) + " " + y + "q16 -12 28 -3"}
                    stroke="#ebdec8"
                    strokeWidth="4"
                    fill="none"
                  />
                </g>
              ))}
            </>
          )}
          {[0, 1].map((i) => (
            <g
              key={i}
              transform={
                "translate(" + (204 + i * 7) + " " + (65 + i * 41) + ")"
              }
            >
              <ellipse rx="30" ry="21" fill="#aa9071" />
              <ellipse cy="-6" rx="30" ry="20" fill="#fffdf8" />
              <ellipse
                cy="-5"
                rx="25"
                ry="16"
                fill={i ? "#c35026" : "#758441"}
              />
              <path
                d="M-14 -5Q-5 -14 9 -11"
                fill="none"
                stroke="#f2d286"
                strokeWidth="3"
              />
            </g>
          ))}
        </>
      )}
    </svg>
  );
}
