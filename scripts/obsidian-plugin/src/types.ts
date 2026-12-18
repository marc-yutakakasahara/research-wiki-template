export interface SourceCounts {
  supported: number;
  contested: number;
  unverified: number;
  refuted: number;
}

export interface SourceRecord {
  id: string;
  name: string;
  category: string;
  platform: string;
  status: "trusted" | "caution" | "unverified" | "blocked" | string;
  named_author: boolean;
  corrections_policy: boolean;
  corrections_issued: number;
  counts: SourceCounts;
  cited_in: string[];
  needs_recheck: string[];
  errata_ids: string[];
  filePath: string;
}

export interface CitationRef {
  rawPath: string;
  quote: string;
  status: string;
}

export interface QuestionsSummary {
  open: string[];
  answered: string[];
  total: number;
  percent: number;
}

export interface ContextEstimate {
  model: string;
  windowTokens: number;
  usedTokens: number;
  percent: number;
  sourceLabel: string;
}
