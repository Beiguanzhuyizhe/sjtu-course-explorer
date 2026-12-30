import { useCallback, useState, useRef, useEffect } from "react";
import type { UI } from "../shared/context";
import { errorText } from "../shared/api";
export function useNotifications() {
  const [toast, notify] = useState("");
  const notifyTimer = useRef(0);
  useEffect(() => () => window.clearTimeout(notifyTimer.current), []);
  const notice = useCallback((txt: string) => {
    notify(txt);
    window.clearTimeout(notifyTimer.current);
    notifyTimer.current = window.setTimeout(() => notify(""), 4500);
  }, []);
  const run: UI["run"] = async (fn, success) => {
    try {
      const result = await fn();
      if (success) notice(success);
      return result;
    } catch (e) {
      notice(errorText(e));
    }
  };

  return { notice, run, toast, notify };
}
