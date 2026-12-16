import { describe, expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";

const WEB_ROOT = path.resolve(import.meta.dir, "../..");

describe("assign-attachments frontend guards", () => {
  const cardSource = fs.readFileSync(
    path.join(WEB_ROOT, "components/SysuAssignAttachments/AttachmentsCard.tsx"),
    "utf8"
  );
  const serviceSource = fs.readFileSync(
    path.join(WEB_ROOT, "services/ext/assignAttachments.ts"),
    "utf8"
  );

  test("AttachmentsCard does not disable retry or silently return null on error", () => {
    expect(cardSource).not.toContain("retry: false");
    expect(cardSource).not.toMatch(/if\s*\(\s*isError\s*\|\|/);
    expect(cardSource).toContain("refetch");
    expect(cardSource).toContain("ext.assign_attachments.load_error");
    expect(cardSource).toContain("ext.assign_attachments.retry");
  });

  test("AttachmentsCard supports cookie-authenticated sessions and token refresh recovery", () => {
    expect(cardSource).toContain("sessionStatus === 'authenticated'");
    expect(serviceSource).toMatch(/listAssignmentAttachments\([\s\S]*access_token\?:\s*string/);
  });

  test("ext.assign_attachments locale keys stay aligned between en and zh", () => {
    const en = JSON.parse(
      fs.readFileSync(path.join(WEB_ROOT, "locales/ext/en.json"), "utf8")
    ).assign_attachments;
    const zh = JSON.parse(
      fs.readFileSync(path.join(WEB_ROOT, "locales/ext/zh.json"), "utf8")
    ).assign_attachments;
    expect(Object.keys(zh).sort()).toEqual(Object.keys(en).sort());
  });
});
