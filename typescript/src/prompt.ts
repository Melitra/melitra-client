import { createRequire } from "node:module";
import type { Interface } from "node:readline/promises";
import type { ReadLineOptions } from "node:readline";
export type InputFrame = { hint: string; footer: string; initial?: string; dock?: boolean };
type Reader = {
  rl: Interface;
  closed: AbortController;
  question(message: string, frame?: InputFrame): Promise<string>;
};
const terminal = createRequire(import.meta.url)("./inline-terminal.cjs");
export const promptReader: (completer?: ReadLineOptions["completer"]) => Reader = terminal.promptReader;
export const waitForReview: <T>(name: string, action: () => Promise<T>) => Promise<T> = terminal.waitForReview;
