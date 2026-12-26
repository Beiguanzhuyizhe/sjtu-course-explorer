import { useState } from "react";
import { ArrowRight, Check, ExternalLink, LoaderCircle } from "lucide-react";
import { api, errorText } from "../api";
import { useApp } from "../context";
import type { DialogView } from "../context";
import type { Kind, SyncMode } from "../types";
import { kindName, refTerm, termText } from "../format";
import { Alert, Modal } from "./Common";

const titles = {
  term: "选择学期",
  authorize: "连接数据源",
  import: "导入开课表",
  key: "DeepSeek 设置",
  storage: "管理本机数据",
  sync: "发起查询",
};
export function Dialogs({ which }: { which: NonNullable<DialogView> }) {
  const {
    term,
    kind,
    setKind,
    setTerm,
    modal,
    session,
    sync,
    refresh,
    notice,
    navigate,
    overview,
  } = useApp();
  const [busy, loading] = useState(false),
    [error, setError] = useState("");
  const [year, choose] = useState(+term.slice(0, 4)),
    [part, semester] = useState(term.at(-1)!);
  const [kindInput, category] = useState<Kind>(kind);
  const [file, selectFile] = useState<File | null>(null),
    [previous, setPrevious] = useState(false),
    [scoped, setScoped] = useState(false);
  const [key, setKey] = useState(""),
    [clear, confirm] = useState("");
  const [scope, setScope] = useState<Kind | "both">("both");
  const [mode, setMode] = useState<SyncMode>("all");
  const { connection: c, job } = session;
  function close() {
    modal(null);
  }
  async function act(action: () => Promise<unknown>, tip = "", keep = false) {
    loading(true);
    setError("");
    try {
      await action();
      await refresh();
      if (tip) notice(tip);
      if (!keep) close();
    } catch (e) {
      setError(errorText(e));
    } finally {
      loading(false);
    }
  }
  return (
    <Modal title={titles[which]} close={close}>
      {which === "term" && (
        <>
          <div className="split">
            <label className="form-label">
              学年
              <select
                value={year}
                onChange={(e) => choose(+e.currentTarget.value)}
              >
                {Array.from({ length: 99 }, (_, i) => 2098 - i).map((v) => (
                  <option key={v} value={v}>
                    {v}–{v + 1}
                  </option>
                ))}
              </select>
            </label>
            <label className="form-label">
              学期
              <select
                value={part}
                onChange={(e) => semester(e.currentTarget.value)}
              >
                <option value="1">1　秋季</option>
                <option value="2">2　春季</option>
                <option value="3">3　夏季</option>
              </select>
            </label>
          </div>
          {overview.saved_terms.length > 0 && (
            <div className="saved-terms">
              <p>本机已有</p>
              {overview.saved_terms.map((t) => (
                <button
                  key={t}
                  onClick={() => {
                    setTerm(t);
                    close();
                  }}
                >
                  {termText(t)}
                </button>
              ))}
            </div>
          )}
          <div className="modal-actions">
            <button
              className="primary"
              onClick={() => {
                setTerm(year + "-" + (year + 1) + "-" + part);
                close();
              }}
            >
              切换学期 <ArrowRight size={16} />
            </button>
          </div>
        </>
      )}
      {which === "authorize" && (
        <>
          <p>
            在课海打开的专用浏览器中登录两个标签页。登录状态由本机浏览器保管，可随时断开。
          </p>
          <div className="status-row">
            <b>教学信息网</b>
            <span>
              <i className={"dot " + (c.school ? "online" : "")} />
              {c.school ? "已连接" : c.opened ? "等待登录" : "未连接"}
            </span>
          </div>
          <div className="status-row">
            <b>选课社区</b>
            <span>
              <i className={"dot " + (c.community ? "online" : "")} />
              {c.community ? "已连接" : c.opened ? "等待登录" : "未连接"}
            </span>
          </div>
          {c.note && <p>{c.note}</p>}
          <div className="modal-actions">
            {c.opened && (
              <button
                className="text-link"
                disabled={busy || job.running}
                onClick={() =>
                  act(() => api.disconnect(false), "已关闭独立窗口", true)
                }
              >
                关闭窗口
              </button>
            )}
            {(!c.school || !c.community) && (
              <button
                className={c.school ? "button" : "primary"}
                disabled={busy || c.opening}
                onClick={() => act(api.connect, "", true)}
              >
                {c.opening
                  ? "正在连接"
                  : c.opened
                    ? "回到登录窗口"
                    : "打开登录窗口"}{" "}
                <ExternalLink size={15} />
              </button>
            )}
            {c.school && (
              <button
                className="primary"
                disabled={job.running}
                onClick={() => modal("sync")}
              >
                选择查询范围 <ArrowRight size={15} />
              </button>
            )}
          </div>
          <button
            className="subtle"
            disabled={job.running || busy}
            onClick={() =>
              act(() => api.disconnect(true), "已清除专用浏览器的登录记录")
            }
          >
            断开并清除登录记录
          </button>
        </>
      )}
      {which === "sync" && (
        <>
          <p>{termText(term)}　·　上年同期作对照</p>
          <label className="form-label">
            课程范围
            <select
              value={scope}
              onChange={(e) => setScope(e.currentTarget.value as Kind | "both")}
            >
              <option value="both">公选课和通识课</option>
              <option value="elective">仅公选课</option>
              <option value="general">仅通识课</option>
            </select>
          </label>
          <label className="form-label">
            查询内容
            <select
              value={mode}
              onChange={(e) => setMode(e.currentTarget.value as SyncMode)}
            >
              <option value="all">开课、人数与社区评分</option>
              <option value="numbers">刷新开课与人数</option>
              <option value="ratings">重新查询所有评分</option>
              <option value="resume">继续查询未完成的评分</option>
            </select>
          </label>
          <p>先显示教务结果，再逐门核对评分。查询期间可继续筛选。</p>
          <div className="modal-actions">
            {(
              mode === "ratings" || mode === "resume" ? !c.community : !c.school
            ) ? (
              <button className="primary" onClick={() => modal("authorize")}>
                先连接数据源 <ArrowRight size={16} />
              </button>
            ) : (
              <button
                className="primary"
                disabled={busy || job.running}
                onClick={async () => {
                  if (scope !== "both") setKind(scope);
                  await sync(
                    mode,
                    scope === "both" ? ["elective", "general"] : [scope],
                  );
                  close();
                  navigate("courses");
                }}
              >
                开始查询 <ArrowRight size={16} />
              </button>
            )}
          </div>
        </>
      )}
      {which === "key" && (
        <>
          <p>
            选填。密钥只留在本次服务内存中。点击扩展兴趣或摘要时，发送兴趣文字或移除联系方式后的点评到
            DeepSeek。课表和登录状态留在本机。
          </p>
          <label className="form-label">
            API 密钥
            <input
              autoComplete="off"
              type="password"
              value={key}
              placeholder={session.ai ? "已启用，输入新密钥可替换" : "sk-…"}
              onChange={(e) => setKey(e.target.value)}
            />
          </label>
          <p className="meta">{session.model}　/　api.deepseek.com</p>
          <div className="modal-actions">
            {session.ai && (
              <button
                className="text-link"
                onClick={() => act(() => api.key(""), "已切换到本机匹配")}
              >
                清除密钥
              </button>
            )}
            <button
              className="primary"
              disabled={!key.trim() || busy}
              onClick={() => act(() => api.key(key), "已保存到本次服务")}
            >
              保存 <Check size={16} />
            </button>
          </div>
        </>
      )}
      {which === "import" && (
        <>
          <p>
            选择教务导出的 XLS、XLSX、CSV 或 TSV
            文件。导入会替换所选学期和类别的对应开课表。
          </p>
          <label className="form-label">
            类别
            <select
              value={kindInput}
              onChange={(e) => category(e.target.value as Kind)}
            >
              <option value="elective">公选课</option>
              <option value="general">通识课</option>
            </select>
          </label>
          <label className="form-label">
            对应学期
            <select
              value={String(previous)}
              onChange={(e) => setPrevious(e.target.value === "true")}
            >
              <option value="false">本期 {term}</option>
              <option value="true">上年对照 {refTerm(term)}</option>
            </select>
          </label>
          <input
            className="file"
            type="file"
            accept=".xlsx,.xls,.csv,.tsv"
            onChange={(e) => selectFile(e.target.files?.[0] || null)}
          />
          <label className="checkbox">
            <input
              type="checkbox"
              checked={scoped}
              onChange={(e) => setScoped(e.target.checked)}
            />
            我确认文件全部为{kindName[kindInput]}，允许缺少类别列
          </label>
          <p className="meta">
            至少包含课程号、课程名称、教学班名称或班号。可附任课教师、上课时间、选课人数、班容量或余量。
          </p>
          <div className="modal-actions">
            <button
              className="primary"
              disabled={!file || busy || job.running}
              onClick={() =>
                file &&
                act(async () => {
                  await api.import(term, kindInput, file, previous, scoped);
                  setKind(kindInput);
                  navigate("courses");
                }, "开课表已更新")
              }
            >
              导入 <ArrowRight size={16} />
            </button>
          </div>
        </>
      )}
      {which === "storage" && (
        <>
          <p>
            清理学期会删除这一学期的开课表、对照、课表、兴趣和试排。切换用户还会清空所有学期、点评、密钥和独立登录记录。
          </p>
          {clear ? (
            <>
              <Alert>
                {clear === "term"
                  ? "确定清除 " + term + " 的个人记录？"
                  : "确定清空本机数据并切换用户？"}{" "}
                此操作无法撤销。
              </Alert>
              <div className="modal-actions">
                <button className="button" onClick={() => confirm("")}>
                  取消
                </button>
                <button
                  className="primary danger"
                  disabled={busy}
                  onClick={() =>
                    act(async () => {
                      if (clear === "term") await api.clear(term);
                      else {
                        await api.reset();
                        sessionStorage.clear();
                        location.replace(location.pathname + "#home");
                        location.reload();
                      }
                    }, "已清除记录")
                  }
                >
                  确定清除
                </button>
              </div>
            </>
          ) : (
            <div className="modal-actions">
              <button
                className="button"
                disabled={job.running}
                onClick={() => confirm("term")}
              >
                清理当前学期
              </button>
              <button
                className="button"
                disabled={job.running}
                onClick={() => confirm("all")}
              >
                切换用户
              </button>
            </div>
          )}
        </>
      )}
      {busy && (
        <p>
          <LoaderCircle size={14} className="spin" /> 正在处理
        </p>
      )}
      {error && <Alert>{error}</Alert>}
    </Modal>
  );
}
