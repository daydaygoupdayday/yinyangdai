// 类型定义 — 与引擎 seed 数据结构对齐。

export interface Character {
  id: string;
  name: string;
  avatar_char: string;
  server: string;
  platform: string;
  guild: string;
  source: string;
  enabled: boolean;
  pinned: boolean;
  demo?: boolean;
  soul_count: number | null;
  six_star_soul: number | null;
  enhanced15: number | null;
  shikigami_count: number | null;
  cumulative_sign: number | null;
  grace: number | null;
  last_update: string;
  source_captured_at?: string | null;
  source_domains?: string[] | null;
}

export interface SoulSub {
  0: string; 1: number; 2: string;
}

/** 御魂子属性明细；raw_value 为导入原始精度，用于精确成长分与用途评估。 */
export interface SoulSubDetail {
  enhancement_count: number | null;
  fixed: boolean;
  raw_value?: number | null;
}

export interface StandardContribution {
  attributeName: string;
  attributeType: string;
  baseWeight: number;
  contribution: number;
  enhancementCount: number;
  enhancementWeight: number;
  kind: "core" | "general";
}

export interface StandardScoreResult {
  contributions: StandardContribution[];
  formula: string;
  matchedRuleId: string;
  matchedRuleName: string;
  score: number;
}

export interface AttributeContribution {
  attribute: string;
  contribution: number;
  effective: boolean;
  value: number;
  weight: number;
}

export interface SoulUseResult {
  useId: string;
  title: string;
  selectorMatched: boolean;
  rawScore: number;
  score: number;
  recommendation: string;
  effectiveGrowthCount: number | null;
  crookedPoints: number;
  remainingUpperBound: number;
  nextCheckpoint: number | null;
  maturity?: string;
  attributeContributions: AttributeContribution[];
  branchResults: { id: string; label: string; selected: boolean }[];
  conversionResults: unknown[];
  hardConstraints: unknown[];
}

export interface GrowthScoreEntry {
  attributeIndex: number;
  attributeType: string;
  score: {
    averageScore: number | null;
    averageUnit: string | null;
    averageValue: number | null;
    estimated: boolean;
    handCount: number | null;
    reason: string | null;
    status: "scoreable" | "notApplicable";
    totalScore: number | null;
  };
}

export interface SoulResultFields {
  standardId?: string;
  standardVersion?: string;
  standard_score?: number;
  composite_score?: number;
  standardScore?: StandardScoreResult;
  growthScores?: GrowthScoreEntry[];
  uses?: SoulUseResult[];
  admission?: {
    admitted: boolean;
    candidateUses: string[];
    rules: [string, string, string][];
  };
  category?: string;
  aggregateRecommendation?: string;
  aggregateDetail?: string;
  data_quality?: string;
  reason_summary?: string;
}

export interface Soul extends SoulResultFields {
  id: string;
  set: string;
  slot: number;
  level: number;
  star: number;
  main_attr: string;
  main_value?: number | null;
  sub_attrs: [string, number, string][];
  sub_attr_details?: SoulSubDetail[] | null;
  score: number;
  is_baby: boolean;
  enhanced: boolean;
  captured_at: string;
  speed?: number;
  locked_in_source?: boolean | null;
  discarded_in_source?: boolean | null;
  equipped_state?: string | null;
  initial_substat_count?: number | null;
  locally_discarded?: boolean;
  recommendation?: string;
  rule_name?: string;
  rule_id?: string;
}

export interface SpeedSoul extends Soul {
  main_speed: number;
  sub_speed: number;
  bonus: number;
}

export interface SoulStats {
  total: number; six_star: number; enhanced15: number; baby: number; shown: number;
}

export interface ShikigamiStats {
  total: number; six_star: number; max_level: number;
  hunling_count?: number | null;
  not_owned: number; not_six_star: number; biography_shards: number;
  cultivate: number; material: number;
  rarity_counts: Record<string, [number, number]>;
}

export interface Assets {
  gold: number; gold_label: string; magatama: number; soul_jade: number;
  stamina: number; blue_ticket: number; arena_score: number; skin: number; charm: number;
  sakura_cake?: number | null; ofuda?: number | null; reverse_scale?: number | null;
  medal?: number | null; merit?: number | null;
}

export interface GuildMember {
  name: string;
  contribution?: number | null;
  active?: boolean | null;
}

export interface Guild {
  name: string; level: number; found_at: string; leader: string;
  captured_at?: string | null;
  members_active: number; members_total: number; funds: number; build: number;
  active_rank: number; war_rank: number; medals: number; breakthrough: number;
  gap_difficulty: number; gap_cleared: number; war_season: number;
  roster: GuildMember[];
}

export type GuildSummary = Pick<Guild, "name" | "level" | "captured_at" | "members_active" | "members_total"> & {
  leaders: GuildMember[];
};

export interface TaskItem {
  no: string; title: string; desc: string; done: boolean | null; badge?: string;
  game_done?: boolean | null; manual_done?: boolean | null;
  known?: boolean; available?: boolean; reward_claimed?: boolean | null;
  progress?: { current: number; target: number; unknown?: number } | null;
}

export interface CbgGood {
  id: string; title: string; price: number; server: string;
  soul_count: number; shikigami_count: number; six_star: number;
}

export interface BarrierCard {
  id: string; name: string; grade: string; hosted: string; expire: string; income: string;
}

export interface Fragment {
  shikigami: string; rarity: string; have: number; need: number; from: string;
}

export interface ScoreStandard {
  id: string; name: string; desc: string; builtin: boolean;
}

export interface PreviewCard {
  key: string; title: string; value: number | null; unit: string; hint: string;
}
