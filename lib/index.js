import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const PROVIDER_NAME = "grant-proposal";
const SKILL_DIR_URL = new URL("../assets/grant-proposal/", import.meta.url);
const SKILL_BODY_URL = new URL("SKILL.md", SKILL_DIR_URL);
const RESOURCE_BASE = {
	kind: "directory",
	path: fileURLToPath(SKILL_DIR_URL)
};
const DESCRIPTION = "基金/项目申报书的工业化辅助流程：解析申报 docx 模板、约束章节结构、按规范生成 matplotlib 图表、依据历史评审意见识别高风险问题、交付前执行结构化自查；内置国自然、省基金、校级课题、大创四套 schema。用于减少格式错误、结构疏漏与重复返工，不替代研究内容创作。";
const CANDIDATE = {
	name: PROVIDER_NAME,
	description: DESCRIPTION,
	invocation: {
		modelInvocable: true,
		userInvocable: true
	},
	provider: PROVIDER_NAME,
	source: "bundled",
	resourceBase: RESOURCE_BASE,
	rank: 640,
	locator: SKILL_BODY_URL
};
const provider = {
	name: PROVIDER_NAME,
	list: () => Promise.resolve([CANDIDATE]),
	async get(_candidate) {
		const raw = await readFile(SKILL_BODY_URL, "utf8");
		return {
			name: CANDIDATE.name,
			description: CANDIDATE.description,
			invocation: CANDIDATE.invocation,
			provider: CANDIDATE.provider,
			source: CANDIDATE.source,
			resourceBase: RESOURCE_BASE,
			content: stripFrontmatter(raw)
		};
	}
};

/** Remove the YAML frontmatter that DSH already exposes through the catalog. */
function stripFrontmatter(raw) {
	const normalized = raw.replace(/^\uFEFF/, "");
	const match = normalized.match(/^---\r?\n[\s\S]*?\r?\n---\r?\n?/);
	return (match === null ? normalized : normalized.slice(match[0].length)).trim();
}

/** Cordis plugin name. */
const name = "grant-proposal";
/** Service required by the bundled provider. */
const inject = ["skills"];
/** Register the bundled grant-proposal provider on `ctx.skills`. */
function apply(ctx) {
	ctx.skills.registerProvider(() => provider);
}
export { apply, inject, name };
