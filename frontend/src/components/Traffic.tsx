import { useState } from "react";
import {
  BarChart,
  Bar,
  ResponsiveContainer,
  Tooltip,
  CartesianGrid,
  XAxis,
  YAxis,
} from "recharts";
import { Activity } from "lucide-react";

const ranges = [20, 60, 1440];
const series = [
  { key: "ALLOW", label: "Allowed", color: "#64e2b2" },
  { key: "HITL", label: "Escalated", color: "#ffc576" },
  { key: "BLOCK", label: "Blocked", color: "#ff8190" },
];
export default function Traffic({
  rows,
  updated,
}: {
  rows: { created_at: string; verdict: string }[];
  updated: number;
}) {
  const [range, set] = useState(60);
  const step = range === 1440 ? 3600000 : range === 60 ? 300000 : 60000;
  const count = (range * 60000) / step;
  const end = Math.floor((updated || Date.now()) / step) * step;
  const start = end - (count - 1) * step;
  const buckets = Array.from({ length: count }, (_, i) => ({
    time: new Date(start + i * step).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }),
    ALLOW: 0,
    HITL: 0,
    BLOCK: 0,
  }));
  let total = 0;
  for (const row of rows) {
    const item =
      buckets[Math.floor((Date.parse(row.created_at) - start) / step)];
    const key = row.verdict === "ESCALATE" ? "HITL" : row.verdict;
    if (item && (key === "ALLOW" || key === "BLOCK" || key === "HITL")) {
      item[key]++;
      total++;
    }
  }
  return (
    <section className="panel traffic">
      <div className="dash-line">
        <h3>
          <Activity size={17} />
          Decision activity
        </h3>
        <div className="ranges">
          {ranges.map((mins, i) => (
            <button
              key={mins}
              aria-pressed={range === mins}
              onClick={() => set(mins)}
            >
              {["20m", "1h", "24h"][i]}
            </button>
          ))}
        </div>
      </div>
      <div className="chart-area">
        {total > 0 ? (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={buckets}
              margin={{ top: 7, right: 10, left: -30, bottom: 0 }}
            >
              <CartesianGrid
                stroke="#2a3b43"
                vertical={false}
                strokeDasharray="3 5"
              />
              <XAxis
                dataKey="time"
                axisLine={false}
                tickLine={false}
                minTickGap={22}
                tick={{ fill: "#9bafb5", fontSize: 11 }}
              />
              <YAxis
                allowDecimals={false}
                axisLine={false}
                tickLine={false}
                tick={{ fill: "#9bafb5", fontSize: 11 }}
              />
              <Tooltip
                cursor={{ fill: "#ffffff08" }}
                contentStyle={{
                  background: "#0a161d",
                  border: "1px solid #334b55",
                  borderRadius: 12,
                  fontSize: 12,
                }}
              />
              {series.map((s) => (
                <Bar
                  key={s.key}
                  name={s.label}
                  dataKey={s.key}
                  stackId="traffic"
                  maxBarSize={32}
                  fill={s.color}
                  isAnimationActive={false}
                />
              ))}
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <div className="chart-empty">No requests in this period</div>
        )}
      </div>
      <div className="legend">
        {series.map((s) => (
          <span key={s.key}>
            <i style={{ background: s.color }} />
            {s.label}
          </span>
        ))}
        <span>
          {total} calls · latest {rows.length} sampled
        </span>
      </div>
    </section>
  );
}
