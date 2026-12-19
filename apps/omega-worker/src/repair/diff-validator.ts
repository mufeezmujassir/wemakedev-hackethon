import { relative, resolve } from "node:path";

export type DiffSummary = { modified: string[]; unauthorized: string[]; protected: string[]; valid: boolean };

export function validateDiff(modifiedPaths: string[], authorizedPaths: string[], protectedPaths: string[]): DiffSummary {
  const normalized = (path: string) => path.replaceAll("\\", "/").replace(/^\.\//, "");
  const modified = modifiedPaths.map(normalized);
  if (modified.some(path => !path || path.startsWith("/") || path.split("/").some(part => part === ".."))) {
    return { modified, unauthorized: modified.filter(path => path.startsWith("/") || path.split("/").includes("..")), protected: [], valid: false };
  }
  const allowed = authorizedPaths.map(normalized);
  const protectedSet = protectedPaths.map(normalized);
  const unauthorized = modified.filter(path => !allowed.some(root => path === root || path.startsWith(`${root}/`)));
  const protectedFiles = modified.filter(path => protectedSet.some(root => path === root || path.startsWith(`${root}/`)));
  return { modified, unauthorized, protected: protectedFiles, valid: unauthorized.length === 0 && protectedFiles.length === 0 };
}

export function safeCandidatePath(root: string, candidate: string): string {
  const resolved = resolve(root, candidate);
  const rel = relative(root, resolved);
  if (!rel || rel.startsWith("..") || resolve(root, rel) !== resolved) throw new Error("Candidate path escapes workspace");
  return resolved;
}
