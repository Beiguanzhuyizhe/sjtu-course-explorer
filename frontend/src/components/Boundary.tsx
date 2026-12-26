import { Component } from "react";
import type { ReactNode } from "react";
export class APIErrorBoundary extends Component<
  { children: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <div className="screen-message">
        <h2>页面加载失败</h2>
        <p>重新加载可以恢复本机已经保存的记录。</p>
        <button className="button" onClick={() => location.reload()}>
          重新加载
        </button>
      </div>
    ) : (
      this.props.children
    );
  }
}
