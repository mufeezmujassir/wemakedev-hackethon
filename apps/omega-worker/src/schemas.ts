import { z } from "zod";

const id = z.uuid();
const text = z.string().min(1).max(4000);
const ids = z.array(id).max(100);
const strings = z.array(z.string().max(500)).max(100);

export const triageSchema = z.strictObject({
  classification: z.enum(["SUSPECTED_BUG", "FEATURE_REQUEST", "REQUIREMENT_CONFLICT", "INSUFFICIENT_INFORMATION", "CONFIGURATION_ISSUE", "USAGE_QUESTION", "DUPLICATE"]),
  summary: text,
  affected_modules: strings,
  priority_recommendation: z.enum(["LOW", "MEDIUM", "HIGH", "CRITICAL"]),
  relevant_requirement_ids: ids,
  conflicting_requirement_ids: ids,
  missing_information: strings,
  clarification_questions: strings,
  investigation_plan: strings,
  decision_summary: text,
  recommended_action: z.enum(["INVESTIGATE", "REQUEST_CLARIFICATION", "HUMAN_REVIEW", "CONFIGURATION_REVIEW", "SUPPORT_REVIEW"]),
});

export const investigationSchema = z.strictObject({
  reproduction_status: z.enum(["REPRODUCED", "NOT_REPRODUCED", "BLOCKED", "INCONCLUSIVE"]),
  summary: text,
  reproduction_steps: strings,
  expected_behavior: z.string().max(4000),
  observed_behavior: z.string().max(4000),
  evidence_ids: ids,
  suspected_root_cause: z.strictObject({ description: z.string().max(4000), file_paths: strings, function_names: strings, evidence_ids: ids }),
  potentially_affected_tenant_ids: ids,
  affected_requirement_ids: ids,
  recommended_regression_test_ids: ids,
  proposed_repair_strategy: z.string().max(4000),
  limitations: strings,
});

export const verificationSchema = z.strictObject({
  verification_status: z.enum(["VERIFIED", "REJECTED", "INCONCLUSIVE"]),
  reproduction_confirmed: z.boolean(),
  root_cause_assessment: text,
  validated_evidence_ids: ids,
  rejected_evidence_ids: ids,
  customer_impacts: z.array(z.strictObject({
    tenant_id: id, requirement_ids: ids, potential_impact: text,
    risk_level: z.enum(["LOW", "MEDIUM", "HIGH", "CRITICAL"]),
  })).max(100),
  required_regression_test_ids: ids,
  unresolved_questions: strings,
  decision_summary: text,
  recommended_action: z.enum(["READY_FOR_REPAIR", "REINVESTIGATE", "ESCALATE", "REQUEST_CLARIFICATION"]),
});

export type Triage = z.infer<typeof triageSchema>;
export type Investigation = z.infer<typeof investigationSchema>;
export type Verification = z.infer<typeof verificationSchema>;

export function routeTriage(value: Triage) {
  if (value.classification === "SUSPECTED_BUG" && value.recommended_action === "INVESTIGATE") return "INVESTIGATE";
  if (value.classification === "INSUFFICIENT_INFORMATION" && value.recommended_action === "REQUEST_CLARIFICATION" && value.clarification_questions.length) return "AWAITING_CLARIFICATION";
  if (value.classification === "FEATURE_REQUEST" && value.recommended_action === "HUMAN_REVIEW") return "FEATURE_NOT_AUTHORIZED";
  if (value.classification === "REQUIREMENT_CONFLICT" && value.recommended_action === "HUMAN_REVIEW" && value.conflicting_requirement_ids.length) return "REQUIREMENT_CHANGE_BLOCKED";
  if (value.classification === "CONFIGURATION_ISSUE" && value.recommended_action === "CONFIGURATION_REVIEW") return "CONFIGURATION_REVIEW_REQUIRED";
  if (value.classification === "USAGE_QUESTION" && value.recommended_action === "SUPPORT_REVIEW") return "SUPPORT_REVIEW_REQUIRED";
  if (value.classification === "DUPLICATE" && value.recommended_action === "HUMAN_REVIEW") return "DUPLICATE_CONFIRMED";
  return "ESCALATED";
}

export function validateEvidence(investigation: Investigation, verification: Verification, evidenceIds: Set<string>) {
  const all = [...investigation.evidence_ids, ...investigation.suspected_root_cause.evidence_ids,
    ...verification.validated_evidence_ids, ...verification.rejected_evidence_ids];
  if (all.some(id => !evidenceIds.has(id))) throw new Error("Agent referenced evidence outside the current investigation");
  if (investigation.reproduction_status === "REPRODUCED" && investigation.evidence_ids.length === 0) throw new Error("Reproduction requires trusted evidence");
  if (verification.recommended_action === "READY_FOR_REPAIR" &&
      (investigation.reproduction_status !== "REPRODUCED" || verification.verification_status !== "VERIFIED" ||
       !verification.reproduction_confirmed || verification.validated_evidence_ids.length === 0)) {
    throw new Error("Ready-for-repair requires independent verified reproduction evidence");
  }
}
