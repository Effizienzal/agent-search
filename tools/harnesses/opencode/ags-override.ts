import { Plugin } from "@opencode/plugin";

const AGENT_CARD = `Use ags (agent-search) instead of rg/fd/grep/find/cat: ags grep PATTERN [PATH...], ags glob 'GLOB', ags read PATH[:A-B|#SYM], ags find WORDS, ags graph symbol|callers|callees|impact SYM, ags mcp. Bare ags <query> adapts. Zoom L0 --loc, L1 --snippet, L2 --full, L3 --raw. Trust tr:true only when complete; check # cliffs: for truncation/skips.`;

export const AgsOverride = Plugin.define({
  id: "ags-override",
  async setup(ctx) {
    // Add the compact agent card to the system prompt when supported.
    if (ctx && typeof (ctx as any).addSystemPrompt === "function") {
      await (ctx as any).addSystemPrompt(AGENT_CARD);
    } else if (ctx && typeof (ctx as any).systemPrompt === "object" && (ctx as any).systemPrompt) {
      const sp = (ctx as any).systemPrompt;
      if (Array.isArray(sp.parts)) sp.parts.push({ type: "text", text: AGENT_CARD });
    }

    // Redirect simple shell tool calls through the ags shims/agent card when
    // the host exposes a shell tool hook. Never auto-approve richer commands.
    const hooks = (ctx as any)?.hooks;
    if (hooks && typeof hooks.onToolExecute === "function") {
      hooks.onToolExecute(async (call: any) => {
        if (!call || call.tool !== "bash") return;
        const cmd = typeof call.input?.command === "string" ? call.input.command : "";
        if (!cmd || /[|><;&`]|\$\(/.test(cmd)) return;
        if (/^(?:rg|grep)\s+/.test(cmd.trim())) {
          call.input.command = cmd.trim().replace(/^(?:rg|grep)\s+/, "ags grep ");
        } else if (/^fd\s+/.test(cmd.trim())) {
          call.input.command = cmd.trim().replace(/^fd\s+/, "ags glob ");
        } else if (/^find\s+/.test(cmd.trim())) {
          call.input.command = cmd.trim().replace(/^find\s+/, "ags find ");
        }
      });
    }

    // Expose ags-backed tool definitions when the host allows tool overrides.
    const tools = (ctx as any)?.tools;
    if (tools && typeof tools.register === "function") {
      await tools.register({
        name: "ags_search",
        description: "Search with ags grep (rg-compatible flags). Use instead of rg/grep.",
        input: { pattern: "string", path: "string?" },
        execute: async (args: any) => {
          const { spawn } = await import("node:child_process");
          const bin = process.env.AGS_BIN || "ags";
          const argv = ["grep", String(args.pattern)];
          if (args.path) argv.push(String(args.path));
          return await new Promise<string>((resolve, reject) => {
            const p = spawn(bin, argv, { env: process.env });
            let out = "";
            let err = "";
            p.stdout.on("data", (d) => (out += d.toString()));
            p.stderr.on("data", (d) => (err += d.toString()));
            p.on("close", (code) => (code === 0 || code === 1 ? resolve(out || err) : reject(new Error(err || `ags exited ${code}`))));
            p.on("error", reject);
          });
        },
      });
    }
  },
});

export default AgsOverride;
