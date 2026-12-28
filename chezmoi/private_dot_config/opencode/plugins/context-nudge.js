// Warns when a session's context grows large: the OpenCode version of claude-context-nudge.
// Every turn re-sends the whole context, so a long session costs more per message.
//
// It checks when you send a prompt and adds one line to the transcript, once per tier per session.
// The model reads that line too, so its text says there's nothing to do.
// Subagent sessions are skipped, since nobody reads them.
//
// It uses the same variables as claude-context-nudge:
//   CLAUDE_CONTEXT_NUDGE_THRESHOLD  first tier to warn at, in tokens (default 200000)
//   CLAUDE_CONTEXT_NUDGE_STEP       tier width, in tokens (default 100000)
//   CLAUDE_CONTEXT_NUDGE_DISABLE    set to any value to disable

const setting = (name, fallback) => {
  const value = process.env[name] ?? ""
  // Whole numbers only: parseInt would read 200k as 200.
  return /^\d+$/.test(value) && Number(value) > 0 ? Number(value) : fallback
}

// The tokens sent for the latest answer. The next turn re-sends about as many.
const contextSize = (messages) => {
  for (const { type, tokens } of messages.toReversed()) {
    if (type !== "assistant" || !tokens) continue
    const size = tokens.input + tokens.cache.read + tokens.cache.write
    if (size) return size
  }
  return 0
}

const nudge = async (ctx, sessionID) => {
  const threshold = setting("CLAUDE_CONTEXT_NUDGE_THRESHOLD", 200000)
  const step = setting("CLAUDE_CONTEXT_NUDGE_STEP", 100000)
  const { parentID, revert } = await ctx.session.get({ sessionID })
  // A notice sent while a revert is staged is dropped with the reverted messages.
  if (parentID || revert) return

  const size = contextSize(await ctx.session.context({ sessionID }))
  if (size < threshold) return
  const tier = Math.floor((size - threshold) / step)
  const key = `tier/${sessionID}`
  if (tier <= ((await ctx.storage.get(key)) ?? -1)) return
  await ctx.storage.set(key, tier)

  const warning = `⚠️ Context is ~${Math.round(size / 1000)}k tokens, re-sent every turn. New task? Start a new session.`
  await ctx.session.synthetic({
    sessionID,
    description: warning,
    text: `Automatic notice for the user, already shown to them. Don't act on it or mention it: ${warning}`,
    resume: false,
  })
}

export default {
  id: "context-nudge",
  async setup(ctx) {
    if (process.env.CLAUDE_CONTEXT_NUDGE_DISABLE) return
    await ctx.session.hook("prompt", async (event) => {
      // Behind a queued prompt, the notice would get a model call of its own. The next unqueued one warns.
      if (event.delivery === "queue") return
      // An error in a prompt hook would stop the prompt from being sent.
      try {
        await nudge(ctx, event.sessionID)
      } catch (error) {
        console.error("context-nudge:", error)
      }
    })
  },
}
