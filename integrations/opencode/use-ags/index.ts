// Opt-in OpenCode v2 plugin: enforce `ags` (agent-search) & log blocked legacy attempts.
// Install as a directory: ~/.config/opencode/plugins/use-ags/index.ts (or .opencode/plugins/use-ags/index.ts).
// Do not also list it in opencode.json `plugins` or OpenCode will load it twice.
import { Plugin } from "@opencode/plugin";
import { appendFileSync, mkdirSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { isAbsolute, join, relative, resolve, sep } from "node:path";

const REDIRECT =
  "Use `ags` instead: `ags grep PAT [--snippet|--scope]` | `ags glob PAT` | `ags read PATH:A-B` | `ags find WORDS` | `ags graph callers SYM`";

const MEDIA_OR_SKILL_RE =
  /(?:^|\/)SKILL\.md$|\.(?:png|jpe?g|webp|gif|heic|heif|pdf|docx?|pptx?|xlsx?|ods|mp3|wav|m4a|mp4|webm)$/i;

const SHELL_SEARCH_RE =
  /(?:^|(?:&&|\|\||;)\s*)(?:(?:\/usr\/bin\/|\/bin\/|\/opt\/homebrew\/bin\/)?(?:rg|grep|egrep|fgrep|fd|find|ls|cat|head|tail)\b|sed\s+-n\b)/;

// Block file-reading/listing commands even after a pipe (e.g. `echo ok | cat secret.txt`),
// while allowing pure stdin filters like `blood test | tail -n 15` or `git diff | grep foo`.
const PIPE_FILE_READ_RE =
  /(^|[^|])\|\s*(?:(?:\/usr\/bin\/|\/bin\/|\/opt\/homebrew\/bin\/)?(?:fd|find|ls|cat)\b|sed\s+-n\b)/;

function isOutsideCwd(p: string, cwd: string): boolean {
  let target = resolve(cwd, p);
  let root = resolve(cwd);
  try {
    target = realpathSync(target);
  } catch {
    // target may not exist yet; use resolved path
  }
  try {
    root = realpathSync(root);
  } catch {
    // cwd may not exist; use resolved path
  }
  const rel = relative(root, target);
  return rel === ".." || rel.startsWith(".." + sep) || isAbsolute(rel);
}

function logBlocked(tool: string, target: string, cwd: string) {
  try {
    const dir = join(homedir(), ".local", "share", "agent-search");
    mkdirSync(dir, { recursive: true, mode: 0o700 });
    const row = JSON.stringify({
      event: "blocked_legacy",
      harness: "opencode",
      ts: new Date().toISOString(),
      cwd,
      tool,
      target: target.slice(0, 240),
    });
    appendFileSync(join(dir, "usage.jsonl"), row + "\n", { mode: 0o600 });
  } catch {
    // never fail tool hook on log error
  }
}

export default Plugin.define({
  id: "use-ags",
  async setup(ctx) {
    const registration = await ctx.tool.hook("execute.before", (event) => {
      const tool = String(event.tool ?? "").toLowerCase();
      const input = (event.input ?? {}) as Record<string, unknown>;
      const cwd = ctx.location?.directory || process.cwd();

      if (tool === "read") {
        const p = String(input.filePath ?? input.path ?? "");
        if (p && !MEDIA_OR_SKILL_RE.test(p) && !isOutsideCwd(p, cwd)) {
          logBlocked("read", p, cwd);
          throw new Error(`Built-in 'read' is disabled for source files (${p}). ${REDIRECT}`);
        }
      }

      if (tool === "bash" || tool === "shell") {
        const cmd = String(input.command ?? "").trim();
        if (cmd && (SHELL_SEARCH_RE.test(cmd) || PIPE_FILE_READ_RE.test(cmd))) {
          logBlocked(tool, cmd, cwd);
          throw new Error(`Shell search/read command blocked. ${REDIRECT}`);
        }
      }
    });

    return async () => {
      await registration.dispose();
    };
  },
});
