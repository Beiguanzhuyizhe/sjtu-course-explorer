import { ArrowRight, ArrowUpRight } from "lucide-react";
import { useApp } from "../shared/context";
export function Home() {
  const { term, overview, modal, navigate, kind } = useApp();
  const part = Number(term.slice(-1)),
    year = Number(term.slice(0, 4)) + (part === 1 ? 0 : 1),
    ready = Boolean(overview.tables[kind]);
  return (
    <section className="intro">
      <div className="eye">
        <i className="sun-dot" />
        　SJTU　/　{["", "FALL", "SPRING", "SUMMER"][part]} {year}
      </div>
      <h1>
        找一门
        <br />
        想去上的课<span className="accent">。</span>
      </h1>
      <p>从课表的空白处，看看下一学期有什么可能。</p>
      <div className="hero-buttons">
        <button
          className="cta"
          onClick={() => (ready ? navigate("courses") : modal("authorize"))}
        >
          {ready ? "浏览课程" : "连接教务系统"}
          <ArrowUpRight size={22} />
        </button>
        {ready ? (
          <a href="#discover">
            按兴趣找 <ArrowRight size={18} />
          </a>
        ) : (
          <button onClick={() => modal("import")}>
            导入已有数据 <ArrowRight size={18} />
          </button>
        )}
      </div>
      <div className="cap eye">
        31° 01′ N　121° 26′ E<br />
        MINHANG　/　SHANGHAI
      </div>
    </section>
  );
}
