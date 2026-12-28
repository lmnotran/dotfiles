import assert from "node:assert/strict"
import { beforeEach, test } from "node:test"
import plugin from "../../chezmoi/private_dot_config/opencode/plugins/context-nudge.js"

const names = ["THRESHOLD", "STEP", "DISABLE"].map((name) => `CLAUDE_CONTEXT_NUDGE_${name}`)
beforeEach(() => names.forEach((name) => delete process.env[name]))

const answer = (size) => ({ type: "assistant", tokens: { input: 10, output: 999999, cache: { read: size - 20, write: 10 } } })

const start = async (messages, session = {}) => {
  const state = { messages, sent: [], store: new Map(), prompt: undefined }
  await plugin.setup({
    session: {
      hook: async (name, callback) => { state[name] = (delivery = "steer") => callback({ sessionID: "ses_test", delivery }) },
      get: async () => session,
      context: async () => state.messages,
      synthetic: async (message) => { state.sent.push(message) },
    },
    storage: { get: async (key) => state.store.get(key), set: async (key, value) => { state.store.set(key, value) } },
  })
  return state
}

test("warns once per tier, without starting the agent", async () => {
  const state = await start([answer(200000)])
  await state.prompt()
  await state.prompt()
  assert.equal(state.sent.length, 1)
  assert.equal(state.sent[0].resume, false)
  assert.match(state.sent[0].description, /200k/)
  state.messages = [answer(299999)]
  await state.prompt()
  assert.equal(state.sent.length, 1)
  state.messages = [answer(300000)]
  await state.prompt()
  assert.equal(state.sent.length, 2)
})

test("stays quiet below the threshold and in a new session", async () => {
  for (const messages of [[answer(199999)], []]) {
    const state = await start(messages)
    await state.prompt()
    assert.deepEqual(state.sent, [])
  }
})

test("uses the latest answer that has tokens", async () => {
  const state = await start([answer(900000), answer(250000), { type: "assistant" }, { type: "user" }])
  await state.prompt()
  assert.match(state.sent[0].description, /250k/)
})

test("leaves a queued prompt alone, and warns on the next one", async () => {
  const state = await start([answer(200000)])
  await state.prompt("queue")
  assert.deepEqual(state.sent, [])
  await state.prompt()
  assert.equal(state.sent.length, 1)
})

test("skips subagent sessions and staged reverts, without using up the tier", async () => {
  for (const session of [{ parentID: "ses_parent" }, { revert: { messageID: "msg_test" } }]) {
    const state = await start([answer(500000)], session)
    await state.prompt()
    assert.deepEqual(state.sent, [])
    assert.equal(state.store.size, 0)
  }
})

test("reads its settings, and falls back when they're invalid", async () => {
  process.env.CLAUDE_CONTEXT_NUDGE_THRESHOLD = "1000"
  process.env.CLAUDE_CONTEXT_NUDGE_STEP = "0"
  const state = await start([answer(1000)])
  await state.prompt()
  assert.equal(state.sent.length, 1)
  for (const invalid of ["lots", "200k", "1e5", "-1", ""]) {
    process.env.CLAUDE_CONTEXT_NUDGE_THRESHOLD = invalid
    const other = await start([answer(199999)])
    await other.prompt()
    assert.deepEqual(other.sent, [], invalid)
  }
})

test("adds no hook when disabled", async () => {
  process.env.CLAUDE_CONTEXT_NUDGE_DISABLE = "1"
  assert.equal((await start([answer(500000)])).prompt, undefined)
})

test("lets the prompt through when a lookup fails", async (t) => {
  t.mock.method(console, "error", () => {})
  const state = await start([answer(500000)])
  state.messages = null
  await state.prompt()
  assert.deepEqual(state.sent, [])
})
