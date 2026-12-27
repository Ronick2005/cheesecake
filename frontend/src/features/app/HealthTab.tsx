import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type { Schemas } from "../../api/client";
import { healthQuery, type Period } from "../../api/queries";
import { AreaChart } from "../../components/AreaChart";
import { QueryState } from "../../components/QueryState";
import { formatPercent, formatSize } from "../../lib/format";
import { useApp } from "./app-context";

type Slot = Schemas["HealthSlot"];

const PERIODS: [Period, string][] = [
  ["day", "24 Hours"],
  ["week", "7 Days"],
];

function slotLabel(at: number, period: Period): string {
  const parts: Intl.DateTimeFormatOptions =
    period === "week"
      ? { weekday: "short", hour: "numeric" }
      : { hour: "numeric", minute: "2-digit" };
  return new Date(at * 1000).toLocaleString([], parts);
}

export function HealthTab() {
  const app = useApp();
  const [period, setPeriod] = useState<Period>("day");
  const health = useQuery(healthQuery(app.name, period));
  return (
    <QueryState query={health}>
      {({ uptime, slots, memory_limit: limit }) => (
        <>
          <section className="cell">
            <div className="head">
              <div>
                <div className="big">
                  {uptime === null ? "No checks yet" : formatPercent(uptime)}
                </div>
                <p className="soft">
                  {uptime === null
                    ? "The first check happens within a minute of the app starting."
                    : "of checks answered. Cheesecake checks the app once a minute while it is meant to be running."}
                </p>
              </div>
              <div className="segments period" role="group" aria-label="Period">
                {PERIODS.map(([id, label]) => (
                  <button key={id} aria-pressed={period === id} onClick={() => setPeriod(id)}>
                    {label}
                  </button>
                ))}
              </div>
            </div>
            <UptimeStrip uptime={uptime} slots={slots} period={period} />
          </section>
          <div className="charts">
            <Usage
              title="Memory"
              slots={slots}
              pick={(slot) => slot.mem}
              period={period}
              least={limit || 1}
              format={formatSize}
              note={limit ? `The limit is ${formatSize(limit)}.` : ""}
            />
            <Usage
              title="Processor"
              slots={slots}
              pick={(slot) => slot.cpu}
              period={period}
              least={10}
              format={(value) => `${value.toFixed(1)}%`}
              note="100% is one full processor."
            />
          </div>
        </>
      )}
    </QueryState>
  );
}

function slotClass(up: number | null): string {
  if (up === null) return "";
  if (up >= 0.999) return "up";
  return up > 0 ? "part" : "down";
}

interface StripProps {
  uptime: number | null;
  slots: Slot[];
  period: Period;
}

function UptimeStrip({ uptime, slots, period }: StripProps) {
  const label = uptime === null ? "No checks yet" : `Uptime ${formatPercent(uptime)}`;
  return (
    <>
      <div className="strip" role="img" aria-label={label}>
        {slots.map(({ at, up }) => (
          <i
            key={at}
            className={slotClass(up)}
            title={`${slotLabel(at, period)}: ${up === null ? "not checked" : `${formatPercent(up)} answered`}`}
          />
        ))}
      </div>
      <div className="legend small soft">
        <span>
          <i className="up" />
          Answered
        </span>
        <span>
          <i className="part" />
          Partly
        </span>
        <span>
          <i className="down" />
          No answer
        </span>
        <span>
          <i />
          Not checked
        </span>
      </div>
    </>
  );
}

interface UsageProps {
  title: string;
  slots: Slot[];
  pick: (slot: Slot) => number | null;
  period: Period;
  /** The chart is at least this high, so small numbers look small. */
  least: number;
  format: (value: number) => string;
  note: string;
}

function Usage({ title, slots, pick, period, least, format, note }: UsageProps) {
  const values = slots.map(pick).filter((value) => value !== null);
  const now = values.at(-1);
  const top = Math.max(least, ...values);
  const points = slots.map((slot) => ({ label: slotLabel(slot.at, period), value: pick(slot) }));
  return (
    <section className="cell">
      <div>
        <h3>{title}</h3>
        <p className="soft small">
          {now === undefined
            ? "Nothing measured yet."
            : `${format(now)} now, ${format(Math.max(...values))} at most. ${note}`}
        </p>
      </div>
      <div className="plot">
        <span className="axis small soft">{format(top)}</span>
        <AreaChart
          points={points}
          max={top}
          label={`${title} over the last ${period}`}
          format={format}
        />
        <div className="ends small soft">
          <span>{points[0]?.label}</span>
          <span>Now</span>
        </div>
      </div>
    </section>
  );
}
