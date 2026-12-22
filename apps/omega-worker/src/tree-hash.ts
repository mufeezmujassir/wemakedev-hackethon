import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { listSource, safePath } from "./safety.js";
import type { WorkerConfig } from "./config.js";

export async function sourceTreeHash(config: WorkerConfig): Promise<string> {
  const files = (await listSource(config, Number.MAX_SAFE_INTEGER)).sort((a, b) => a.localeCompare(b, "en"));
  const digest = createHash("sha256");
  for (const relative of files) {
    const absolute = await safePath(config.targetRepoPath, relative);
    digest.update(relative.replaceAll("\\\\", "/"));
    digest.update("\\0");
    digest.update(await readFile(absolute, "utf8"));
    digest.update("\\0");
  }
  return digest.digest("hex");
}
