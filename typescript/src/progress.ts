import type { Node } from "./graph.js";
import type { OnEvent } from "./executor.js";

/** `true` renders a compact single-line bar; a function is used as the event callback. */
export type Progress = boolean | OnEvent;

export function makeProgress(
  progress: Progress | undefined,
  total: number,
): { onEvent?: OnEvent; close?: () => void } {
  if (!progress) return {};
  if (typeof progress === "function") return { onEvent: progress };

  let done = 0;
  let current = "";
  const render = () => {
    const filled = total > 0 ? Math.round((done / total) * 18) : 0;
    const bar = "█".repeat(filled) + " ".repeat(18 - filled);
    process.stderr.write(`\r${current.padEnd(22).slice(0, 22)} |${bar}| ${done}/${total}`);
  };
  const onEvent: OnEvent = (state, node: Node) => {
    if (state === "start") current = node.op;
    else if (state === "done") done++;
    else if (state === "error") current = `✗ ${node.op}`;
    render();
  };
  return { onEvent, close: () => process.stderr.write("\n") };
}
