/**
 * Host half of the todo-notes bundle.
 *
 * Owns the only durable copy of the notes: one JSON file under the harness
 * home (`$DSH_HOME/todo-notes/notes.json`, default `~/.dsh/todo-notes/notes.json`),
 * served over one same-origin route so the browser page can read and replace it.
 * The route is loopback-only: a deployment that listens beyond 127.0.0.1
 * refuses these personal notes instead of leaking them.
 */
import { mkdir, readFile, rename, writeFile } from 'node:fs/promises'
import { homedir } from 'node:os'
import { dirname, join } from 'node:path'

/** Same-origin resource path the Client half fetches. */
const ROUTE = '/plugin/todo-notes/data'
/** Largest accepted request body: notes are plain text and stay small. */
const BODY_LIMIT_BYTES = 1024 * 1024
/** Largest accepted item count. */
const MAX_ITEMS = 2000
/** Largest accepted item text length. */
const MAX_TEXT = 4000

/** @returns the absolute notes file path for this user. */
function notesFile() {
  const home = process.env.DSH_HOME && process.env.DSH_HOME.trim() !== ''
    ? process.env.DSH_HOME
    : join(homedir(), '.dsh')
  return join(home, 'todo-notes', 'notes.json')
}

/** @returns whether the socket peer is this machine. */
function loopback(request) {
  const address = request.socket.remoteAddress ?? ''
  return address === '127.0.0.1' || address === '::1' || address === '::ffff:127.0.0.1'
}

/** Write one JSON response. */
function send(response, status, payload) {
  const body = JSON.stringify(payload)
  response.statusCode = status
  response.setHeader('content-type', 'application/json; charset=utf-8')
  response.setHeader('cache-control', 'no-store')
  response.end(body)
}

/**
 * Normalize one stored or submitted notes document.
 * @param value - parsed JSON.
 * @returns the normalized document, or undefined when it is not a notes document.
 */
function normalizeDocument(value) {
  if (value === null || typeof value !== 'object' || !Array.isArray(value.items)) return undefined
  if (value.items.length > MAX_ITEMS) return undefined
  const items = []
  for (const raw of value.items) {
    if (raw === null || typeof raw !== 'object') return undefined
    const { id, text, done, createdAt } = raw
    if (typeof id !== 'string' || id.length === 0 || id.length > 80) return undefined
    if (typeof text !== 'string' || text.length === 0 || text.length > MAX_TEXT) return undefined
    if (typeof done !== 'boolean') return undefined
    const created = typeof createdAt === 'number' && Number.isFinite(createdAt) ? createdAt : Date.now()
    items.push({ id, text, done, createdAt: created })
  }
  return { items }
}

/** Serialize writes so two fast saves cannot interleave. */
let writeChain = Promise.resolve()

/**
 * Replace the notes file atomically.
 * @param document - normalized document.
 * @returns resolution after the rename.
 */
async function store(document) {
  const file = notesFile()
  const directory = dirname(file)
  const temporary = `${file}.tmp`
  await mkdir(directory, { recursive: true })
  await writeFile(temporary, `${JSON.stringify(document, null, 2)}\n`, 'utf8')
  await rename(temporary, file)
}

/**
 * Read the notes document.
 * @returns the stored document, or an empty one before the first save.
 */
async function load() {
  let raw
  try {
    raw = await readFile(notesFile(), 'utf8')
  } catch (error) {
    if (error !== null && typeof error === 'object' && error.code === 'ENOENT') return { items: [] }
    throw error
  }
  let parsed
  try {
    parsed = JSON.parse(raw)
  } catch {
    throw new Error('todo-notes: the stored notes file is not valid JSON')
  }
  const document = normalizeDocument(parsed)
  if (document === undefined) throw new Error('todo-notes: the stored notes file has an unknown shape')
  return document
}

/**
 * Answer one notes request.
 * @param request - incoming HTTP request.
 * @param response - response owner.
 */
async function handle(request, response) {
  if (!loopback(request)) {
    send(response, 403, { error: 'forbidden' })
    return
  }
  try {
    if (request.method === 'GET') {
      send(response, 200, await load())
      return
    }
    if (request.method !== 'PUT') {
      response.setHeader('allow', 'GET, PUT')
      send(response, 405, { error: 'method-not-allowed' })
      return
    }
    const chunks = []
    let size = 0
    for await (const chunk of request) {
      size += chunk.length
      if (size > BODY_LIMIT_BYTES) {
        send(response, 413, { error: 'too-large' })
        return
      }
      chunks.push(chunk)
    }
    let payload
    try {
      payload = JSON.parse(Buffer.concat(chunks).toString('utf8'))
    } catch {
      send(response, 400, { error: 'invalid-json' })
      return
    }
    const document = normalizeDocument(payload)
    if (document === undefined) {
      send(response, 400, { error: 'invalid-document' })
      return
    }
    const previous = writeChain
    const written = previous.then(() => store(document))
    writeChain = written.catch(() => {})
    await written
    send(response, 200, { ok: true, savedAt: Date.now() })
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    send(response, 500, { error: 'storage-failed', message })
  }
}

export const inject = ['webServer']

/**
 * Register the notes route for the lifetime of this plugin.
 * @param ctx - Host plugin context.
 */
export function apply(ctx) {
  ctx.effect(() => ctx.webServer.register({ kind: 'exact', path: ROUTE, handler: handle }), 'todo-notes: notes route')
}
