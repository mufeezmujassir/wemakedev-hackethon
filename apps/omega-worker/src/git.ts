// Never resolve Git from a repository-controlled working directory or PATH.
export const gitExecutable = process.platform === "win32"
  ? "C:/Program Files/Git/cmd/git.exe"
  : "/usr/bin/git";
