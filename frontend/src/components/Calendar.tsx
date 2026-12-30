import { ArrowRight } from "lucide-react";
import { useApp } from "../shared/context";
import { days, period, weeks, span } from "../shared/format";
import { initialFilters } from "../shared/types";
import {
  calendarBlocks,
  intersects,
  range,
  type EventSlot,
} from "../shared/calendar";

export function Calendar({
  events,
  week,
  weekend,
  preview,
}: {
  events: EventSlot[];
  week: number;
  weekend: boolean;
  preview: boolean;
}) {
  const { setFilters, navigate, view } = useApp();
  function findSlot(day: number, start: number, end: number) {
    setFilters({
      ...initialFilters,
      day: String(day),
      period: start === end ? String(start) : start + "-" + end,
      week,
    });
    navigate("courses");
  }
  const count = weekend ? 7 : 5;
  const periods = 2 * Math.ceil(Math.max(14, ...events.map((e) => e.end)) / 2);
  const active = events.filter((e) => !week || e.weeks.includes(week));
  return (
    <div className="calendar-scroll">
      <div className={"calendar " + (weekend ? "seven" : "five")}>
        <div className="day-label" />
        {days.slice(0, count).map((d) => (
          <div className="day-label" key={d}>
            {d}
          </div>
        ))}
        {range(periods).map((p) => (
          <div
            key={p}
            className={"time " + (p % 2 ? "odd" : "")}
            style={{ gridColumn: 1, gridRow: p + 1 }}
          >
            {p}
          </div>
        ))}
        {range(count).flatMap((day) =>
          calendarBlocks(active, day, periods).map(({ start, end, group }) => {
            const label =
              days[day - 1] +
              (start === end ? "第" + start : start + "至" + end) +
              "节";
            return (
              <div
                key={day + "-" + start}
                className="cell"
                style={{
                  gridColumn: day + 1,
                  gridRow: start + 1 + " / span " + (end - start + 1),
                }}
              >
                {!group.length && !preview && (
                  <button
                    className="slot-query"
                    aria-label={"查找" + label + "的课"}
                    onClick={() => findSlot(day, start, end)}
                  >
                    <span>
                      找课 <ArrowRight size={12} />
                    </span>
                  </button>
                )}
                {group.map((e, i) => {
                  const conflict = group.some(
                    (other) => other !== e && intersects(e, other),
                  );
                  return (
                    <div
                      className={
                        "event " +
                        (e.planned ? "trial " : "") +
                        (conflict ? "conflicted" : "")
                      }
                      key={i}
                      title={period(e) + " · " + weeks(e.weeks)}
                    >
                      {e.owner && !preview ? (
                        <button
                          className="schedule-course"
                          onClick={() => view({ row: e.owner! })}
                        >
                          {e.name}
                        </button>
                      ) : (
                        <b>{e.name}</b>
                      )}
                      {(!week || start !== e.start || end !== e.end) && (
                        <small>
                          {span(e.start, e.end)} 节
                          {week ? "" : " · " + weeks(e.weeks)}
                        </small>
                      )}
                      {conflict && <small>有冲突</small>}
                    </div>
                  );
                })}
              </div>
            );
          }),
        )}
      </div>
    </div>
  );
}
