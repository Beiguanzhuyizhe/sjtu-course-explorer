import { useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Check,
  ChevronDown,
  Plus,
  X,
  Edit3,
} from "lucide-react";
import { useApp } from "../context";
import { api } from "../api";
import { days, period, span, termText, weeks } from "../format";
import type { Commitment, Meeting, Schedule, Section } from "../types";
import { initialFilters } from "../types";
import { Alert, Modal, PageTitle } from "../components/Common";

type EventSlot = Commitment & { planned?: boolean; owner?: Section };
const range = (n: number) => Array.from({ length: n }, (_, i) => i + 1);
const intersects = (x: Meeting, y: Meeting) =>
  x.day === y.day &&
  x.start <= y.end &&
  y.start <= x.end &&
  x.weeks.some((w) => y.weeks.includes(w));

function Editor({
  initial,
  onSave,
  close,
}: {
  initial?: Commitment;
  onSave: (m: Commitment) => void;
  close: () => void;
}) {
  const [m, set] = useState<Commitment>(
    initial || { name: "", day: 1, start: 1, end: 2, weeks: range(16) },
  );
  const [more, expand] = useState(m.weeks.some((x) => x > 20));
  function update(fields: Partial<Commitment>) {
    set((v) => ({ ...v, ...fields }));
  }
  return (
    <Modal title={initial ? "编辑时段" : "手动添加"} close={close}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (m.weeks.length && m.name.trim())
            onSave({ ...m, name: m.name.trim() });
        }}
      >
        <label className="form-label">
          课程或安排
          <input
            required
            maxLength={128}
            placeholder="例如，实验课"
            value={m.name}
            onChange={(e) => update({ name: e.currentTarget.value })}
          />
        </label>
        <div className="three">
          <label className="form-label">
            星期
            <select
              value={m.day}
              onChange={(e) => update({ day: Number(e.currentTarget.value) })}
            >
              {days.map((v, i) => (
                <option key={v} value={i + 1}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label className="form-label">
            开始节
            <select
              value={m.start}
              onChange={(e) =>
                update({
                  start: Number(e.currentTarget.value),
                  end: Math.max(m.end, Number(e.currentTarget.value)),
                })
              }
            >
              {range(20).map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label className="form-label">
            结束节
            <select
              value={m.end}
              onChange={(e) => update({ end: Number(e.currentTarget.value) })}
            >
              {range(20)
                .filter((v) => v >= m.start)
                .map((v) => (
                  <option key={v}>{v}</option>
                ))}
            </select>
          </label>
        </div>
        <div className="form-label">
          上课周次　<span>{weeks(m.weeks)}</span>
        </div>
        <div className="week-shortcuts">
          {["1–16 周", "2–17 周", "单周", "双周", "清空"].map((txt, i) => (
            <button
              key={txt}
              type="button"
              onClick={() =>
                update({
                  weeks: [
                    range(16),
                    range(17).slice(1),
                    range(17).filter((v) => v % 2),
                    range(17).filter((v) => !(v % 2)),
                    [],
                  ][i],
                })
              }
            >
              {txt}
            </button>
          ))}
        </div>
        <div className="week-pills">
          {range(more ? 32 : 20).map((w) => (
            <button
              key={w}
              className={m.weeks.includes(w) ? "active" : ""}
              type="button"
              aria-pressed={m.weeks.includes(w)}
              onClick={() =>
                update({
                  weeks: m.weeks.includes(w)
                    ? m.weeks.filter((v) => v !== w)
                    : [...m.weeks, w].sort((a, b) => a - b),
                })
              }
            >
              {w}
            </button>
          ))}
        </div>
        {!more && (
          <button
            type="button"
            className="text-link"
            onClick={() => expand(true)}
          >
            21–32 周 <ChevronDown size={13} />
          </button>
        )}
        <div className="modal-actions">
          <button
            className="primary"
            disabled={!m.weeks.length || !m.name.trim()}
            type="submit"
          >
            保存时段 <Check size={16} />
          </button>
        </div>
      </form>
    </Modal>
  );
}

function Calendar({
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
  function findSlot(day: number, start: number) {
    setFilters({
      ...initialFilters,
      day: String(day),
      period: String(start),
      week,
    });
    navigate("courses");
  }
  const maxPeriod = Math.max(14, ...events.map((e) => e.end));
  const active = events.filter((e) => !week || e.weeks.includes(week));
  return (
    <div className="calendar-scroll">
      <div className={"calendar " + (weekend ? "seven" : "five")}>
        <div className="day-label" />
        {days.slice(0, weekend ? 7 : 5).map((day) => (
          <div className="day-label" key={day}>
            {day}
          </div>
        ))}
        {range(Math.ceil(maxPeriod / 2)).map((n) => {
          const start = n * 2 - 1,
            end = start + 1;
          return (
            <div key={n} className="calendar-row">
              <div className="time">{span(start, end)}</div>
              {range(weekend ? 7 : 5).map((day) => {
                const group = active.filter(
                  (e) => e.day === day && e.end >= start && e.start <= end,
                );
                return (
                  <div key={day} className="cell">
                    {!group.length && !preview && (
                      <button
                        className="slot-query"
                        aria-label={
                          "查找" + days[day - 1] + start + "至" + end + "节的课"
                        }
                        onClick={() => findSlot(day, start)}
                      >
                        <span>
                          找课 <ArrowRight size={12} />
                        </span>
                      </button>
                    )}
                    {group.map((e, i) => {
                      const overlaps = active.some(
                        (other) =>
                          other !== e &&
                          intersects(e, other) &&
                          Math.max(e.start, other.start) <= end &&
                          Math.min(e.end, other.end) >= start,
                      );
                      return (
                        <div
                          className={
                            "event " +
                            (e.planned ? "trial " : "") +
                            (overlaps ? "conflicted" : "")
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
                          {(!week || e.start !== start || e.end !== end) && (
                            <small>
                              {span(e.start, e.end)} 节
                              {week ? "" : " · " + weeks(e.weeks)}
                            </small>
                          )}
                          {overlaps && <small>有冲突</small>}
                        </div>
                      );
                    })}
                  </div>
                );
              })}
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function Timetable() {
  const { overview, term, run, refresh, notice, navigate, view } = useApp();
  const original = overview.profile.schedule;
  const [preview, setPreview] = useState<Schedule | null>(null),
    [edit, setEdit] = useState<number | null>(null);
  const schedule = preview || original;
  const [week, chooseWeek] = useState(0);
  const [weekend, showWeekend] = useState<boolean | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const plans = overview.plans;
  const events: EventSlot[] = [
    ...schedule.entries,
    ...plans.flatMap((s) =>
      s.meetings.map((m) => ({ ...m, name: s.name, planned: true, owner: s })),
    ),
  ];
  const maxWeek = Math.max(18, ...events.flatMap((x) => x.weeks));
  const hasWeekend = events.some((x) => x.day > 5);
  const show = weekend ?? hasWeekend;
  const expired = overview.profile.planned.filter(
    (p) => !plans.some((r) => r.kind === p.kind && r.section === p.section),
  );
  const conflicts = events.filter((x, i) =>
    events.some((y, j) => j > i && intersects(x, y)),
  );
  async function save(next: Schedule) {
    const result = await run(
      () => api.schedule(next),
      "课表已保存，课程冲突已重算",
    );
    if (result) {
      setPreview(null);
      await refresh();
    }
  }
  async function adjust(entries: Commitment[]) {
    const next = { ...schedule, entries };
    if (preview) setPreview(next);
    else await save(next);
  }
  async function parse(data: File) {
    const result = await run(() => api.pdf(data));
    if (!result) return;
    if (result.term !== term) {
      notice("这份课表是 " + termText(result.term) + "，请先切换学期。");
      return;
    }
    setPreview(result);
    chooseWeek(0);
    showWeekend(null);
  }
  async function remove(kind: Section["kind"], section: string) {
    if (await run(() => api.plan(term, { kind, section }, false), "已移出试排"))
      await refresh();
  }
  return (
    <>
      <PageTitle
        right={
          <>
            <input
              hidden
              type="file"
              ref={file}
              accept="application/pdf,.pdf"
              onChange={(e) => {
                const f = e.currentTarget.files?.[0];
                if (f) parse(f);
                e.currentTarget.value = "";
              }}
            />
            <button className="button" onClick={() => file.current?.click()}>
              导入课表 <ArrowUp size={16} />
            </button>
            <button className="primary" onClick={() => setEdit(-1)}>
              <Plus size={16} />
              手动添加
            </button>
          </>
        }
      />
      {preview && (
        <div className="preview-message">
          <div>
            已识别 {preview.entries.length} 个时段，确认后替换本学期已选课表。
            {preview.warnings.map((x, i) => (
              <p key={i}>{x}</p>
            ))}
          </div>
          <div className="actions">
            <button className="text-link" onClick={() => setPreview(null)}>
              取消预览
            </button>
            <button className="primary" onClick={() => save(preview)}>
              确认导入 <Check size={15} />
            </button>
          </div>
        </div>
      )}
      <div className="schedule-layout section">
        <section>
          <div className="between calendar-tools">
            <div className="flex">
              <button
                aria-label="上一周"
                disabled={week <= 0}
                onClick={() => chooseWeek(week - 1)}
              >
                <ArrowLeft size={17} />
              </button>
              <select
                className="week-select"
                aria-label="选择周次"
                value={week}
                onChange={(e) => chooseWeek(Number(e.target.value))}
              >
                <option value="0">整学期</option>
                {range(maxWeek).map((v) => (
                  <option value={v} key={v}>
                    第 {v} 周
                  </option>
                ))}
              </select>
              <button
                aria-label="下一周"
                onClick={() => chooseWeek(week + 1)}
                disabled={week >= maxWeek}
              >
                <ArrowRight size={17} />
              </button>
            </div>
            <div className="flex calendar-key">
              <span>
                <i /> 已选
              </span>
              <span>
                <i /> 试排
              </span>
              <label>
                显示周末{" "}
                <input
                  type="checkbox"
                  checked={show}
                  onChange={(e) => showWeekend(e.currentTarget.checked)}
                />
              </label>
            </div>
          </div>
          <Calendar
            events={events}
            week={week}
            weekend={show}
            preview={!!preview}
          />
          {!preview && (
            <p className="meta calendar-hint">
              点空白格查找该时段的
              {overview.tables.elective || overview.tables.general
                ? "课，仍会核对整学期冲突"
                : "课"}
              。
            </p>
          )}
          {!show && hasWeekend && (
            <button className="text-link" onClick={() => showWeekend(true)}>
              有周末课程，展开查看
            </button>
          )}
        </section>
        <aside className="plan-list panel">
          <div className="between flex">
            <h3>试排清单</h3>
            <span className="accent">
              {Number(
                plans.reduce((a, b) => a + (b.credits || 0), 0).toFixed(1),
              )}{" "}
              学分
            </span>
          </div>
          {conflicts.length ? (
            <Alert>存在时间冲突，已在课表中标出。</Alert>
          ) : (
            <p>
              {plans.length
                ? "当前各时段没有冲突。"
                : "在课程行右侧点加号加入试排。"}
            </p>
          )}
          {plans.map((s) => (
            <div className="plan-item between" key={s.section}>
              <div>
                <button
                  className="schedule-course"
                  disabled={!!preview}
                  onClick={() => view({ row: s })}
                >
                  {s.name}
                </button>
                <span className="meta">
                  {s.teacher}　{s.meetings.map(period).join("、")}
                </span>
              </div>
              <button
                aria-label={"移出 " + s.name}
                onClick={() => remove(s.kind, s.section)}
              >
                <X size={17} />
              </button>
            </div>
          ))}
          {expired.map((s) => (
            <div className="plan-item between" key={s.section}>
              <p>{s.section} 已不在开课表</p>
              <button onClick={() => remove(s.kind, s.section)}>移除</button>
            </div>
          ))}
          <button className="button" onClick={() => navigate("courses")}>
            查找其他课程 <ArrowRight size={16} />
          </button>
          <div className="saved-slots">
            <h4>已选时段　{schedule.entries.length}</h4>
            {!schedule.entries.length && <p>可导入教务 PDF 或手动添加。</p>}
            {schedule.entries.map((e, i) => (
              <div className="plan-item between" key={i}>
                <div>
                  <b>{e.name}</b>
                  <span className="meta">
                    {period(e)} · {weeks(e.weeks)}
                  </span>
                </div>
                <div className="actions">
                  <button
                    onClick={() => setEdit(i)}
                    aria-label={"编辑 " + e.name}
                  >
                    <Edit3 size={14} />
                  </button>
                  <button
                    aria-label={"移除 " + e.name}
                    onClick={() =>
                      adjust(schedule.entries.filter((_, j) => j !== i))
                    }
                  >
                    <X size={15} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </aside>
      </div>
      {edit !== null && (
        <Editor
          initial={edit < 0 ? undefined : schedule.entries[edit]}
          close={() => setEdit(null)}
          onSave={(m) => {
            const entries = [...schedule.entries];
            if (edit === -1) entries.push(m);
            else entries[edit] = m;
            adjust(entries);
            setEdit(null);
          }}
        />
      )}
    </>
  );
}
