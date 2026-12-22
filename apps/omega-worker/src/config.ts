import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { z } from "zod";

export const projectRoot = resolve(fileURLToPath(new URL("../../..", import.meta.url)));
const rootEnvFile = resolve(projectRoot, ".env");
if (existsSync(rootEnvFile)) process.loadEnvFile(rootEnvFile);
const workerEnvFile = resolve(projectRoot, "apps/omega-worker/.env");
const inheritedInternalToken = process.env.INTERNAL_API_TOKEN;
if (existsSync(workerEnvFile)) process.loadEnvFile(workerEnvFile);
if (inheritedInternalToken) process.env.INTERNAL_API_TOKEN = inheritedInternalToken;

const schema = z.object({
  BACKEND_BASE_URL: z.url().default("http://127.0.0.1:8000"),
  INTERNAL_API_TOKEN: z.string().min(32),
  OMEGA_WORKER_ID: z.string().min(1).default("promisegate-worker-01"),
  OMEGA_POLL_INTERVAL_MS: z.coerce.number().int().min(1000).default(10000),
  OMEGA_HEARTBEAT_INTERVAL_MS: z.coerce.number().int().min(1000).default(30000),
  OMEGA_JOB_TIMEOUT_MS: z.coerce.number().int().min(1000).default(600000),
  OMEGA_TOOL_TIMEOUT_MS: z.coerce.number().int().min(1000).default(60000),
  OMEGA_MAX_TOOL_OUTPUT_BYTES: z.coerce.number().int().min(1024).max(65536).default(65536),
  OMEGA_SQLITE_PATH: z.string().default("data/omega.sqlite"),
  OMEGA_WORKSPACE_ROOT: z.string().default("."),
  TARGET_REPO_PATH: z.string().default("examples/MiniERP"),
  OMEGA_ALLOWED_TESTS: z.string().default(""),
  OMEGA_PYTHON: z.string().default(".venv/Scripts/python.exe"),
  LLM_PROVIDER: z.string().optional(),
  LLM_MODEL: z.string().optional(),
  OMEGA_MODEL: z.string().optional(),
  OMEGA_MODEL_API_KEY: z.string().min(1),
  OMEGA_PROVIDER_COOLDOWN_MS: z.coerce.number().int().min(1000).default(60000),
  OMEGA_PROVIDER_MAX_DEFERRALS: z.coerce.number().int().min(0).max(10).default(3),
  OMEGA_MODEL_CALL_BUDGET: z.coerce.number().int().min(1).default(12),
  OMEGA_INPUT_TOKEN_BUDGET: z.coerce.number().int().min(256).default(12000),
  OMEGA_OUTPUT_TOKEN_BUDGET: z.coerce.number().int().min(128).default(2000),
  ALLOW_ISOLATED_REPAIR: z.enum(["true", "false"]).default("false"),
  TIRION_EXECUTABLE: z.string().optional(),
  TIRION_REPAIR_TIMEOUT_MS: z.coerce.number().int().min(1000).default(600000),
  REPAIR_MAX_ATTEMPTS: z.coerce.number().int().min(1).max(2).default(2),
  REPAIR_MAX_OUTPUT_BYTES: z.coerce.number().int().min(1024).max(1048576).default(65536),
  ALLOW_AUTONOMOUS_PR_CREATION: z.enum(["true", "false"]).default("false"),
  SONARQUBE_SCANNER: z.string().optional(),
});

export type WorkerConfig = ReturnType<typeof loadConfig>;

export function loadConfig(env: NodeJS.ProcessEnv = process.env) {
  const normalized = {
    ...env,
    BACKEND_BASE_URL: env.BACKEND_BASE_URL || env.BACKEND_URL,
    OMEGA_MODEL_API_KEY: env.OMEGA_MODEL_API_KEY || env.MODEL_API_KEY,
    LLM_PROVIDER: env.LLM_PROVIDER || env.MODEL_PROVIDER,
    LLM_MODEL: env.LLM_MODEL || env.MODEL_NAME,
  };
  const values = schema.parse(normalized);
  const model = values.OMEGA_MODEL || (values.LLM_PROVIDER && values.LLM_MODEL && `${values.LLM_PROVIDER}:${values.LLM_MODEL}`);
  if (!model || !/^[a-z][a-z0-9-]*:.+$/i.test(model) || model.startsWith("echo:")) {
    throw new Error("A real vendor:model is required (OMEGA_MODEL or LLM_PROVIDER and LLM_MODEL)");
  }
  return {
    projectRoot,
    backendBaseUrl: values.BACKEND_BASE_URL.replace(/\/$/, ""),
    internalToken: values.INTERNAL_API_TOKEN,
    workerId: values.OMEGA_WORKER_ID,
    pollIntervalMs: values.OMEGA_POLL_INTERVAL_MS,
    heartbeatIntervalMs: values.OMEGA_HEARTBEAT_INTERVAL_MS,
    jobTimeoutMs: values.OMEGA_JOB_TIMEOUT_MS,
    toolTimeoutMs: values.OMEGA_TOOL_TIMEOUT_MS,
    maxOutputBytes: values.OMEGA_MAX_TOOL_OUTPUT_BYTES,
    sqlitePath: resolve(projectRoot, values.OMEGA_SQLITE_PATH),
    workspaceRoot: resolve(projectRoot, values.OMEGA_WORKSPACE_ROOT),
    targetRepoPath: resolve(projectRoot, values.TARGET_REPO_PATH),
    pythonPath: resolve(projectRoot, values.OMEGA_PYTHON),
    executablePath: resolve(projectRoot, values.OMEGA_PYTHON),
    runnerType: "PYTEST" as "PYTEST" | "NPM_TEST" | "VITEST",
    workingDirectory: resolve(projectRoot, values.TARGET_REPO_PATH),
    approvedTestRoots: ["tests"],
    allowedSourceRoots: ["app"],
    protectedPaths: [".env", ".git", "data"],
    allowedTests: values.OMEGA_ALLOWED_TESTS.split(",").map(s => s.trim()).filter(Boolean),
    model,
    modelApiKey: values.OMEGA_MODEL_API_KEY,
    providerCooldownMs: values.OMEGA_PROVIDER_COOLDOWN_MS,
    providerMaxDeferrals: values.OMEGA_PROVIDER_MAX_DEFERRALS,
    modelCallBudget: values.OMEGA_MODEL_CALL_BUDGET,
    inputTokenBudget: values.OMEGA_INPUT_TOKEN_BUDGET,
    outputTokenBudget: values.OMEGA_OUTPUT_TOKEN_BUDGET,
    allowIsolatedRepair: values.ALLOW_ISOLATED_REPAIR === "true",
    tirionExecutable: values.TIRION_EXECUTABLE ? resolve(projectRoot, values.TIRION_EXECUTABLE) : undefined,
    repairTimeoutMs: values.TIRION_REPAIR_TIMEOUT_MS,
    repairMaxAttempts: values.REPAIR_MAX_ATTEMPTS,
    maxRepairOutputBytes: values.REPAIR_MAX_OUTPUT_BYTES,
    allowAutonomousPrCreation: values.ALLOW_AUTONOMOUS_PR_CREATION === "true",
    sonarqubeScanner: values.SONARQUBE_SCANNER ? resolve(projectRoot, values.SONARQUBE_SCANNER) : undefined,
  };
}
