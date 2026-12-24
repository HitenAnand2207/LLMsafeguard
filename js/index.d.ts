export type ValueType =
  | "PATENT" | "PRIVATE_KEY" | "CERTIFICATE" | "JWT" | "API_KEY" | "PASSWORD" | "SECRET" | "IBAN" | "GSTIN"
  | "EMAIL" | "CREDIT_CARD" | "SSN" | "BANK_ACCOUNT" | "AADHAAR" | "PHONE" | "DATE_OF_BIRTH" | "PAN" | "PASSPORT"
  | "IP_ADDRESS" | (string & {});

export interface Match { type: ValueType; start: number; end: number }
export interface Finding { category: string; severity: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL"; description: string }
export interface Held { label: string; type: ValueType; tool: string | null; reason: "policy" | "link" }

export interface Report {
  outcome: "passed" | "redacted" | "flagged" | "blocked";
  /** The text with sensitive values replaced by labels. */
  text: string;
  values: Match[];
  injection: Finding[];
  confidential: Finding[];
}

export interface CustomRule {
  /** For example EMPLOYEE_ID. */
  type: string;
  /** A regular expression. Name a group `value` to hide only that part. */
  pattern?: string;
  flags?: string;
  /** Exact words to hide, such as customer names. */
  values?: string[];
  /** Treat it like a credential: never given to a tool unless listed for it. */
  secret?: boolean;
}

export interface Options {
  /** Which types each tool may receive: { send_email: ["EMAIL"], "*": [] } */
  tools?: Record<string, ValueType[]>;
  /** Built-in types to leave alone. */
  ignore?: ValueType[];
  /** Exact values that are never hidden. */
  allow?: string[];
  custom?: CustomRule[];
  /** Which injection findings give the outcome "blocked". Default: high. */
  block?: "high" | "medium" | "never";
}

export interface SavedSession { tag: string; values: [string, ValueType, string | number][] }

export interface Restorer {
  feed(chunk: string): string;
  flush(): string;
}

export class Session {
  private constructor();
  readonly vault: Map<string, string | number>;
  readonly held: Held[];
  readonly counts: Record<string, number>;
  protect<T>(data: T): T;
  /** The labels and real values. Store it like a password. */
  export(): SavedSession;
  restore<T>(data: T): T;
  release<T>(tool: string, args: T, options?: { allow?: ValueType[] }): { args: T; held: Held[] };
  /** Set `tool` and `json` for tool arguments that stream in as JSON text. */
  stream(options?: { tool?: string; json?: boolean }): Restorer;
}

export class Safeguard {
  constructor(options?: Options);
  session(tag?: string): Session;
  load(data: SavedSession): Session;
  scan(text: string): Report;
  find(text: string): Match[];
  isBlocked(findings: Finding[]): boolean;
}
