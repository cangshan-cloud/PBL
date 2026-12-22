export type AdapterPreviewIdentity = { source_sha256: string };

const SHA256 = /^[0-9a-f]{64}$/;

export function csvQualityIssues(payload: unknown): string[] {
  if (!payload || typeof payload !== "object" || !("detail" in payload)) return [];
  const detail = payload.detail;
  if (!detail || typeof detail !== "object" || !("quality_report" in detail)) return [];
  const report = detail.quality_report;
  if (!report || typeof report !== "object" || !("errors" in report) || !Array.isArray(report.errors)) return [];
  return report.errors.filter((item): item is string => typeof item === "string" && !!item.trim()).slice(0, 20);
}

export function prepareAdapterImportBody(body: FormData, preview: AdapterPreviewIdentity | null, previewInvalidated = false): FormData {
  body.delete("expected_source_sha256");
  if (body.get("normalize_cn_csv") !== "true") return body;
  if (previewInvalidated) throw new Error("文件已更换或适配检查未通过，请重新预览后再适配导入");
  if (!preview) return body;
  if (!SHA256.test(preview.source_sha256)) {
    throw new Error("适配预览缺少有效的原文件 SHA-256，请重新预览");
  }
  body.set("expected_source_sha256", preview.source_sha256);
  return body;
}
