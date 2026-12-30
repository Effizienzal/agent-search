import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { spawn } from "node:child_process";

function runAgs(argv: string[]): Promise<string> {
  const bin = process.env.AGS_BIN || "ags";
  return new Promise((resolve, reject) => {
    const p = spawn(bin, argv, { env: process.env });
    let out = "";
    let err = "";
    p.stdout.on("data", (d) => (out += d.toString()));
    p.stderr.on("data", (d) => (err += d.toString()));
    p.on("close", (code) => {
      if (code === 0 || code === 1) resolve(out || err);
      else reject(new Error(err || `ags exited ${code}`));
    });
    p.on("error", reject);
  });
}

export default function agsOverride(pi: ExtensionAPI) {
  pi.registerTool({
    name: "grep",
    description: "Search files with ags grep (rg-compatible flags, L0-L3 zoom).",
    parameters: {
      type: "object",
      properties: {
        pattern: { type: "string" },
        path: { type: "string" },
        flags: { type: "array", items: { type: "string" } },
      },
      required: ["pattern"],
    },
    async execute(args: any) {
      const argv = ["grep", ...(Array.isArray(args.flags) ? args.flags : []), String(args.pattern)];
      if (args.path) argv.push(String(args.path));
      return runAgs(argv);
    },
  });

  pi.registerTool({
    name: "find",
    description: "Find files with ags find (supports --name, --path, --changed, --content).",
    parameters: {
      type: "object",
      properties: {
        words: { type: "array", items: { type: "string" } },
        flags: { type: "array", items: { type: "string" } },
      },
    },
    async execute(args: any) {
      const argv = ["find", ...(Array.isArray(args.flags) ? args.flags : []), ...(Array.isArray(args.words) ? args.words.map(String) : [])];
      return runAgs(argv);
    },
  });

  pi.registerTool({
    name: "read",
    description: "Read files with ags read (PATH[:A-B|#SYM], --raw for L3).",
    parameters: {
      type: "object",
      properties: {
        path: { type: "string" },
        flags: { type: "array", items: { type: "string" } },
      },
      required: ["path"],
    },
    async execute(args: any) {
      const argv = ["read", ...(Array.isArray(args.flags) ? args.flags : []), String(args.path)];
      return runAgs(argv);
    },
  });
}

export { agsOverride };
