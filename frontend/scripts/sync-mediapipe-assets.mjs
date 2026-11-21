import crypto from "node:crypto"
import fs from "node:fs"
import path from "node:path"
import { fileURLToPath } from "node:url"

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
const frontendRoot = path.resolve(__dirname, "..")

const wasmSrcDir = path.join(
  frontendRoot,
  "node_modules",
  "@mediapipe",
  "tasks-vision",
  "wasm",
)
const wasmDestDir = path.join(frontendRoot, "public", "mediapipe", "wasm")

if (!fs.existsSync(wasmSrcDir)) {
  console.warn(
    `[sync-mediapipe-assets] Skipping WASM sync: ${wasmSrcDir} not found. Run 'bun install' in frontend/.`,
  )
  process.exit(0)
}

fs.mkdirSync(wasmDestDir, { recursive: true })

const copied = []
for (const entry of fs.readdirSync(wasmSrcDir)) {
  const srcPath = path.join(wasmSrcDir, entry)
  if (!fs.statSync(srcPath).isFile()) continue
  const destPath = path.join(wasmDestDir, entry)
  fs.copyFileSync(srcPath, destPath)
  const buf = fs.readFileSync(destPath)
  const sha256 = crypto.createHash("sha256").update(buf).digest("hex")
  copied.push({ file: entry, size_bytes: buf.length, sha256 })
}

const pkgJson = JSON.parse(
  fs.readFileSync(
    path.join(
      frontendRoot,
      "node_modules",
      "@mediapipe",
      "tasks-vision",
      "package.json",
    ),
    "utf-8",
  ),
)

const manifestPath = path.join(
  frontendRoot,
  "public",
  "mediapipe",
  "manifest.json",
)
fs.mkdirSync(path.dirname(manifestPath), { recursive: true })
fs.writeFileSync(
  manifestPath,
  `${JSON.stringify(
    {
      package: "@mediapipe/tasks-vision",
      version: pkgJson.version,
      files: copied,
    },
    null,
    2,
  )}\n`,
  "utf-8",
)

console.log(
  `[sync-mediapipe-assets] Synced ${copied.length} WASM runtime files from @mediapipe/tasks-vision@${pkgJson.version}.`,
)
