import { useLayoutEffect, useState, useRef } from "react";
import { ArrowRight } from "lucide-react";
import { api, errorText } from "../shared/api";
import { useApp } from "../shared/context";
import type { Kind, ImportPreview } from "../shared/types";
import { kindName, refTerm } from "../shared/format";
import { Alert } from "./Common";

export function ImportForm({
  setWriting,
}: {
  setWriting: (active: boolean) => void;
}) {
  const mounted = useRef(true);
  useLayoutEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const { term, kind, setKind, navigate, notice, refresh, session } = useApp();
  const [change, show] = useState<ImportPreview | null>(null),
    [error, fail] = useState(""),
    [busy, loading] = useState(false);
  const [kindInput, category] = useState<Kind>(kind);
  const [file, selectFile] = useState<File | null>(null),
    [previous, setPrevious] = useState(false),
    [scoped, setScoped] = useState(false);

  function reset() {
    show(null);
    fail("");
  }
  async function submit() {
    if (!file || busy) return;
    const input = { term, kind: kindInput, data: file, previous, scoped };
    loading(true);
    fail("");
    try {
      const diff = change ?? (await api.previewImport(input));
      if (!mounted.current) return;
      if (diff.confirm && !change) {
        show(diff);
        return;
      }
      setWriting(true);
      await api.import(input, diff.token);
      if (!mounted.current) return;
      setKind(kindInput);
      navigate("courses");
      notice("开课表已更新");
      await refresh({ discard: true });
    } catch (e) {
      show(null);
      fail(errorText(e));
    } finally {
      setWriting(false);
      loading(false);
    }
  }
  return (
    <>
      <p>
        选择教务导出的 XLS、XLSX、CSV 或 TSV
        文件。导入会替换所选学期和类别的对应开课表。
      </p>
      <label className="form-label">
        类别
        <select
          disabled={busy}
          value={kindInput}
          onChange={(e) => {
            category(e.target.value as Kind);
            reset();
          }}
        >
          <option value="elective">公选课</option>
          <option value="general">通识课</option>
        </select>
      </label>
      <label className="form-label">
        对应学期
        <select
          disabled={busy}
          value={String(previous)}
          onChange={(e) => {
            setPrevious(e.target.value === "true");
            reset();
          }}
        >
          <option value="false">本期 {term}</option>
          <option value="true">上年对照 {refTerm(term)}</option>
        </select>
      </label>
      <input
        className="file"
        disabled={busy}
        type="file"
        accept=".xlsx,.xls,.csv,.tsv"
        onChange={(e) => {
          selectFile(e.target.files?.[0] || null);
          reset();
        }}
      />
      <label className="checkbox">
        <input
          type="checkbox"
          disabled={busy}
          checked={scoped}
          onChange={(e) => {
            setScoped(e.target.checked);
            reset();
          }}
        />
        我确认文件全部为{kindName[kindInput]}，允许缺少类别列
      </label>
      <p className="meta">
        至少包含课程号、课程名称、教学班名称或班号。可附任课教师、上课时间、选课人数、班容量或余量。
      </p>

      {change && (
        <Alert>
          <p>
            导入预览 · 原有 {change.before} 个班，导入后 {change.after} 个班。
          </p>
          {change.warnings.map((w) => (
            <p key={w}>{w}</p>
          ))}
          {change.removed.length > 0 && (
            <details>
              <summary>将移除 {change.removed.length} 个班</summary>
              <p>{change.removed.join("、")}</p>
            </details>
          )}
          {change.affected.length > 0 && (
            <p>试排受影响 · {change.affected.join("、")}</p>
          )}
          {!busy && <p>关闭窗口可取消，原表将保持不变。</p>}
        </Alert>
      )}
      {error && <Alert>{error}</Alert>}
      <div className="modal-actions">
        <button
          className="primary"
          disabled={!file || busy || session.job.running}
          onClick={submit}
        >
          {change ? "确认替换" : "导入"}
          <ArrowRight size={16} />
        </button>
      </div>
    </>
  );
}
