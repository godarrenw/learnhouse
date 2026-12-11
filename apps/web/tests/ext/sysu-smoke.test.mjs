import { describe, expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";

import {
  EXT_CONFIG_SECTION,
  getExtConfig,
  getExtConfigSection,
} from "../../components/SysuTools/shared/extConfig.ts";

const WEB_ROOT = path.resolve(import.meta.dir, "../..");

describe("extConfig helpers", () => {
  test("returns empty object when org or ext config is absent", () => {
    expect(getExtConfigSection(null)).toEqual({});
    expect(getExtConfigSection({})).toEqual({});
    expect(getExtConfigSection({ config: { config: { [EXT_CONFIG_SECTION]: null } } })).toEqual({});
  });

  test("preserves falsy values 0 and false while falling back on empty/missing values", () => {
    const org = {
      config: {
        config: {
          [EXT_CONFIG_SECTION]: {
            enabled: false,
            limit: 0,
            empty: "",
            url: "https://learn.sysu-sam.com/avatar",
          },
        },
      },
    };
    expect(getExtConfig(org, "enabled", true)).toBe(false);
    expect(getExtConfig(org, "limit", 10)).toBe(0);
    expect(getExtConfig(org, "empty", "fallback")).toBe("fallback");
    expect(getExtConfig(org, "missing", "fallback")).toBe("fallback");
    expect(getExtConfig(org, "url", "")).toBe("https://learn.sysu-sam.com/avatar");
  });
});

describe("SYSU-SAM key ext routes and locale bundles exist", () => {
  const requiredPaths = [
    "app/orgs/[orgslug]/(withmenu)/checkin/[session]",
    "app/orgs/[orgslug]/(withmenu)/copilot",
    "app/orgs/[orgslug]/(withmenu)/trail",
    "app/orgs/[orgslug]/dash/assignments",
    "app/orgs/[orgslug]/dash/tools/checkin",
    "components/SysuStudent/Tutor/StudentTutorDrawer.tsx",
    "components/SysuStudent/KnowledgeGraph/KnowledgeGraphView.tsx",
    "locales/ext/knowledge.en.json",
    "locales/ext/knowledge.zh.json",
  ];

  for (const rel of requiredPaths) {
    test(`path exists: ${rel}`, () => {
      expect(fs.existsSync(path.join(WEB_ROOT, rel))).toBe(true);
    });
  }

  test("knowledge ext locales keep en and zh keys aligned", () => {
    const en = JSON.parse(fs.readFileSync(path.join(WEB_ROOT, "locales/ext/knowledge.en.json"), "utf8"));
    const zh = JSON.parse(fs.readFileSync(path.join(WEB_ROOT, "locales/ext/knowledge.zh.json"), "utf8"));
    expect(Object.keys(zh).sort()).toEqual(Object.keys(en).sort());
  });
});
