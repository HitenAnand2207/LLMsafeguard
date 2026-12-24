// Keep private data out of AI models, and out of the wrong tools.
// Mirrors python/llmsafeguard/{engine,session}.py: change both together.
// Runs in Node, browsers, Deno, Bun and edge runtimes. No dependencies.
import RULES from "./rules.js";

const SEVERITIES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"];
const BLOCK_LEVELS = { never: 9, high: 2, medium: 1 };

const digits = (text) => text.replace(/[^0-9]/g, "");

const VALIDATORS = {
  card(text) {
    const all = digits(text);
    if (all.length === 16) return true; // a mistyped card number is still hidden
    let total = 0;
    [...all].reverse().forEach((char, index) => {
      const digit = Number(char) * (1 + (index % 2));
      total += digit > 9 ? digit - 9 : digit;
    });
    return total % 10 === 0;
  },
  iban(text) {
    const compact = text.replaceAll(" ", "");
    const number = [...(compact.slice(4) + compact.slice(0, 4))].map((c) => parseInt(c, 36)).join("");
    return [...number].reduce((rest, digit) => (rest * 10 + Number(digit)) % 97, 0) === 1;
  },
  ipv4: (text) => text.split(".").every((part) => Number(part) < 256 && (part === "0" || part[0] !== "0")),
  phone: (text) => digits(text).length >= 8 && digits(text).length <= 15,
};

const group = (rules) => rules.map((rule) => [rule, rule.patterns.map((p) => new RegExp(p, "is"))]);
const VALUES = RULES.values.map((rule) => [rule, new RegExp(rule.pattern, `dg${rule.flags ?? ""}`)]);
const INJECTION = group(RULES.injection);
const CONFIDENTIAL = group(RULES.confidential);
const SECRET_TYPES = RULES.values.filter((rule) => rule.secret).map((rule) => rule.type);
const LOOKALIKE = new RegExp(`[${Object.keys(RULES.lookalikes).join("")}]`, "g");
const SPACES = /[\u00a0\u2000-\u200a\u202f\u205f\u3000]/g;
const FLAG_EMOJI = /\u{1f3f4}[\u{e0020}-\u{e007e}]{1,7}\u{e007f}/gu;
const TAGS = /[\u{e0020}-\u{e007e}]/gu;
const BASE64 = /[A-Za-z0-9+/]{24,4000}={0,2}/g;

/** Undo cheap disguises: full-width letters, lookalikes, zero-width characters. */
const plain = (text) =>
  text
    .normalize("NFKC")
    .replace(/\p{Cf}/gu, "")
    .replace(LOOKALIKE, (char) => RULES.lookalikes[char])
    .replace(/\s+/g, " ");

/** The text as a person sees it, plus any instructions encoded inside it. */
function readings(text) {
  const found = [plain(text)];
  for (const [match] of [...text.matchAll(BASE64)].slice(0, 50)) {
    try {
      const bytes = Uint8Array.from(atob(match.replace(/=+$/, "")), (c) => c.charCodeAt(0));
      found.push(plain(new TextDecoder("utf-8", { fatal: true }).decode(bytes)));
    } catch {
      // Not text.
    }
  }
  return found;
}

const search = (groups, texts) =>
  groups
    .filter(([, patterns]) => patterns.some((pattern) => texts.some((text) => pattern.test(text))))
    .map(([rule]) => ({ category: rule.category, severity: rule.severity ?? "MEDIUM", description: rule.description }));

function findInjection(text) {
  const texts = readings(text);
  const hidden = [...text.replace(FLAG_EMOJI, "").matchAll(TAGS)]
    .map(([char]) => String.fromCharCode(char.codePointAt(0) - 0xe0000))
    .join("");
  if (!hidden) return search(INJECTION, texts);
  const finding = {
    category: "HIDDEN_TEXT",
    severity: "HIGH",
    description: "Contains invisible characters that spell out text",
  };
  return [finding, ...search(INJECTION, [...texts, plain(hidden)])];
}

/** Remove invisible characters that spell out text. Flag emoji use some, so those stay. */
function stripHidden(text) {
  const flags = text.match(FLAG_EMOJI) ?? [];
  return text
    .split(FLAG_EMOJI)
    .map((part, index) => part.replace(TAGS, "") + (flags[index] ?? ""))
    .join("");
}

function findValues(original, rules, allow) {
  const text = original.replace(SPACES, " ");
  const hits = [];
  const exact = [];
  rules.forEach(([rule, pattern], priority) => {
    const validate = VALIDATORS[rule.validate];
    for (const match of text.matchAll(pattern)) {
      const [start, end] = match.indices.groups?.value ?? match.indices[0];
      const value = text.slice(start, end);
      if (start === end || allow.has(value) || (validate && !validate(value))) continue;
      // In a database address, "password@host" looks like an email address; it is not.
      if (exact.some(([s, e]) => start < e && s < end)) continue;
      if (rule.exact) exact.push([start, end]);
      hits.push({ start, end, priority, type: rule.type });
    }
  });
  // Overlaps become one match covering both, named by the earlier rule, so no
  // part of a value is left behind.
  hits.sort((a, b) => a.start - b.start || a.end - b.end || a.priority - b.priority);
  const merged = [];
  for (const hit of hits) {
    const last = merged.at(-1);
    if (last && hit.start < last.end) {
      last.end = Math.max(last.end, hit.end);
      if (hit.priority < last.priority) Object.assign(last, { priority: hit.priority, type: hit.type });
    } else {
      merged.push({ ...hit });
    }
  }
  return merged.map(({ type, start, end }) => ({ type, start, end }));
}

/** Custom rules come first, so they win over the built-in ones. */
function buildRules(ignore, custom) {
  const known = RULES.values.map((rule) => rule.type);
  const unknown = [...ignore].filter((type) => !known.includes(type));
  if (unknown.length) throw new Error(`Unknown type in ignore: ${unknown.join(", ")}. Known: ${known.join(", ")}`);
  const rules = custom.map((rule) => {
    if (!/^[A-Z][A-Z0-9_]{0,30}$/.test(rule.type ?? "")) {
      throw new Error(`A custom type must look like EMPLOYEE_ID, not ${rule.type}`);
    }
    if (rule.values?.length) {
      const words = [...rule.values].sort((a, b) => b.length - a.length);
      const escaped = words.map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
      return [rule, new RegExp(`(?<!\\w)(?:${escaped.join("|")})(?!\\w)`, "dgi")];
    }
    if (rule.pattern) return [rule, new RegExp(rule.pattern, `dg${rule.flags ?? ""}`)];
    throw new Error(`The custom rule ${rule.type} needs a pattern or a list of values`);
  });
  return [...rules, ...VALUES.filter(([rule]) => !ignore.has(rule.type))];
}

const LABEL = /\[[A-Z][A-Z0-9_]*_[0-9]+(?:_[a-z0-9]{1,8})?\]/g;
const ONLY_LABEL = new RegExp(`^${LABEL.source}$`);
const PARTIAL_LABEL = /\[[A-Za-z0-9_]{0,60}$/;
const SECRET_KEY = /(?:password|passwd|pwd|secret|api[_-]?key|(?:access|auth|refresh)[_-]?token|private[_-]?key)$/i;
// Images, signatures and model reasoning must reach the provider byte for byte.
const OPAQUE = /^(?:data:[^,]{0,200};base64,|[A-Za-z0-9+/_-]{1000,}={0,2}$)/;
const OPAQUE_KEYS = new Set(["signature", "thoughtSignature", "thought_signature", "encrypted_content"]);
const OPAQUE_TYPES = new Set(["thinking", "redacted_thinking", "image", "audio", "input_audio"]);
const LINK_OPENERS = [["](<", ">"], ['src="', '"'], ["src='", "'"], ['href="', '"'], ["href='", "'"]];

/**
 * Would text added here become part of a web address?
 *
 * An injected prompt can ask the model to answer with an image whose address
 * contains your data; showing the answer would then send it to the attacker.
 */
function inLink(before) {
  const line = before.slice(before.lastIndexOf("\n") + 1).replaceAll("\\", "/").toLowerCase();
  const word = line.match(/\S*$/)[0];
  if (word.includes("//") || word.includes("](") || /(?:src|href)=/.test(word)) return true;
  return LINK_OPENERS.some(([opener, closer]) => {
    const at = line.lastIndexOf(opener);
    return at >= 0 && !line.slice(at + opener.length).includes(closer);
  });
}

/** The decoded contents of the string that is still open at the end of raw JSON. */
function openJsonString(raw) {
  let rest = raw.replace(/"(?:[^"\\]|\\.)*"/gs, "");
  rest = rest.slice(rest.lastIndexOf('"') + 1);
  try {
    return JSON.parse(`"${rest}"`);
  } catch {
    return rest;
  }
}

/** Fills labels in while text streams through, even when one is split across chunks. */
class Restorer {
  #session;
  #tool;
  #json;
  #seen = "";
  #pending = "";

  constructor(session, { tool = null, json = false } = {}) {
    this.#session = session;
    this.#tool = tool;
    this.#json = json;
  }

  feed(chunk) {
    const text = this.#pending + chunk;
    const partial = text.search(PARTIAL_LABEL);
    const cut = partial < 0 ? text.length : partial;
    this.#pending = text.slice(cut);
    return this.#fill(text.slice(0, cut));
  }

  flush() {
    const rest = this.#pending;
    this.#pending = "";
    return this.#fill(rest);
  }

  #fill(text) {
    const { vault } = this.#session;
    const filled = text.replace(LABEL, (label, at) => {
      if (!vault.has(label)) return label;
      const seen = this.#seen + text.slice(0, at);
      if (!this.#session._mayFill(label, this.#tool, this.#json ? openJsonString(seen) : seen)) return label;
      const value = String(vault.get(label));
      return this.#json ? JSON.stringify(value).slice(1, -1) : value;
    });
    this.#seen += text;
    return filled;
  }
}

/** One conversation. The same value always gets the same label within it. */
export class Session {
  #guard;
  #suffix;
  #labels = new Map();
  #kinds = new Map();
  #numbers = {};

  constructor(guard, { tag = "", values = [] } = {}) {
    this.#guard = guard;
    this.#suffix = tag ? `_${tag}` : "";
    /** What each label stands for. Lives in memory only. */
    this.vault = new Map();
    /** Labels that were not filled in, and why. */
    this.held = [];
    for (const [label, kind, value] of values) {
      this.#remember(label, kind, value);
      this.#numbers[kind] = Math.max(this.#numbers[kind] ?? 0, parseInt(label.slice(kind.length + 2), 10));
    }
  }

  #remember(label, kind, value) {
    this.#labels.set(`${kind}:${value}`, label);
    this.#kinds.set(label, kind);
    this.vault.set(label, value);
  }

  /** The labels and real values, for keeping a conversation elsewhere. Store it like a password. */
  export() {
    const values = [...this.vault].map(([label, value]) => [label, this.#kinds.get(label), value]);
    return { tag: this.#suffix.slice(1), values };
  }

  /** How many different values of each type are hidden. */
  get counts() {
    const totals = {};
    for (const kind of this.#kinds.values()) totals[kind] = (totals[kind] ?? 0) + 1;
    return totals;
  }

  #label(kind, value, text = "") {
    const key = `${kind}:${value}`;
    if (!this.#labels.has(key)) {
      let label;
      do {
        this.#numbers[kind] = (this.#numbers[kind] ?? 0) + 1;
        label = `[${kind}_${this.#numbers[kind]}${this.#suffix}]`;
      } while (text.includes(label)); // the text may already contain this label by chance
      this.#remember(label, kind, value);
    }
    return this.#labels.get(key);
  }

  /** Replace sensitive values in a text, a list of messages or any nested data. */
  protect(data) {
    if (typeof data === "string") return this.#protectText(data);
    if (Array.isArray(data)) return data.map((item) => this.protect(item));
    if (isPlainObject(data)) {
      if (OPAQUE_TYPES.has(data.type)) return data;
      return Object.fromEntries(
        Object.entries(data).map(([key, value]) => [this.protect(key), this.#protectItem(key, value)])
      );
    }
    if (Number.isSafeInteger(data) && String(data).length >= 9) {
      const text = String(data);
      const [found] = this.#guard.find(text);
      if (found && found.start === 0 && found.end === text.length) return this.#label(found.type, data);
    }
    return data;
  }

  #protectItem(key, value) {
    if (OPAQUE_KEYS.has(key)) return value;
    if (typeof value === "string" && value) {
      if (key === "arguments") {
        // Tool calls carry their arguments as JSON text.
        let parsed;
        try {
          parsed = JSON.parse(value);
        } catch {
          // Not JSON: treated as ordinary text below.
        }
        if (parsed && typeof parsed === "object") {
          const safe = JSON.stringify(this.protect(parsed));
          return safe === JSON.stringify(parsed) ? value : safe;
        }
      }
      const { ignore, allow } = this.#guard;
      if (SECRET_KEY.test(key) && !ONLY_LABEL.test(value) && !ignore.has("PASSWORD") && !allow.has(value)) {
        return this.#label("PASSWORD", value);
      }
    }
    return this.protect(value);
  }

  #protectText(original) {
    if (OPAQUE.test(original)) return original;
    const text = stripHidden(original);
    let out = "";
    let cursor = 0;
    for (const { type, start, end } of this.#guard.find(text)) {
      out += text.slice(cursor, start) + this.#label(type, text.slice(start, end), text);
      cursor = end;
    }
    return out + text.slice(cursor);
  }

  /** Fill labels back in for the person reading the answer. Labels inside links stay. */
  restore(data) {
    return this.#walk(data, null);
  }

  /**
   * Fill labels in for a tool, but only with the types that tool may have.
   * `allow` overrides the `tools` setting for this call. With neither, a tool
   * gets everything except credentials and anything inside a link.
   */
  release(tool, args, { allow } = {}) {
    const before = this.held.length;
    return { args: this.#walk(args, tool, allow), held: this.held.slice(before) };
  }

  /** Like restore, for an answer that arrives in pieces: feed() each one, then flush(). */
  stream(options) {
    return new Restorer(this, options);
  }

  #walk(data, tool, permitted) {
    if (typeof data === "string") {
      if (this.vault.has(data)) return this._mayFill(data, tool, "", permitted) ? this.vault.get(data) : data;
      return data.replace(LABEL, (label, at) =>
        this.vault.has(label) && this._mayFill(label, tool, data.slice(0, at), permitted)
          ? String(this.vault.get(label))
          : label
      );
    }
    if (Array.isArray(data)) return data.map((item) => this.#walk(item, tool, permitted));
    if (isPlainObject(data)) {
      return Object.fromEntries(
        Object.entries(data).map(([key, value]) => [
          this.#walk(key, tool, permitted),
          this.#walk(value, tool, permitted),
        ])
      );
    }
    return data;
  }

  /** @internal */
  _mayFill(label, tool, before, permitted) {
    const type = this.#kinds.get(label);
    const { tools, secrets } = this.#guard;
    if (tool !== null && permitted === undefined) {
      permitted = Object.hasOwn(tools, tool) ? tools[tool] : tools["*"];
    }
    let reason = null;
    if (permitted) reason = permitted.includes(type) ? null : "policy";
    else if (tool !== null && secrets.has(type)) reason = "policy";
    else if (inLink(before)) reason = "link";
    if (reason) this.held.push({ label, type, tool, reason });
    return reason === null;
  }
}

const isPlainObject = (data) =>
  data !== null && typeof data === "object" && [Object.prototype, null].includes(Object.getPrototypeOf(data));

/** Settings shared by many conversations. See index.d.ts for the options. */
export class Safeguard {
  #rules;

  constructor({ tools = {}, ignore = [], allow = [], custom = [], block = "high" } = {}) {
    if (!Object.hasOwn(BLOCK_LEVELS, block)) {
      throw new Error(`block must be one of ${Object.keys(BLOCK_LEVELS).join(", ")}, not ${block}`);
    }
    this.tools = tools;
    this.ignore = new Set(ignore);
    this.allow = new Set(allow);
    this.block = block;
    this.secrets = new Set([...SECRET_TYPES, ...custom.filter((rule) => rule.secret).map((rule) => rule.type)]);
    this.#rules = buildRules(this.ignore, custom);
    const known = new Set([...this.#rules.map(([rule]) => rule.type), ...this.ignore, ...SECRET_TYPES]);
    for (const [tool, types] of Object.entries(tools)) {
      if (!Array.isArray(types) || types.some((type) => !known.has(type))) {
        throw new Error(`The types for the tool ${tool} must be a list of known types, not ${JSON.stringify(types)}`);
      }
    }
  }

  session(tag = "") {
    return new Session(this, { tag });
  }

  /** Continue a conversation saved with session.export(). */
  load(data) {
    return new Session(this, data);
  }

  find(text) {
    return findValues(text, this.#rules, this.allow);
  }

  isBlocked(findings) {
    return findings.some((finding) => SEVERITIES.indexOf(finding.severity) >= BLOCK_LEVELS[this.block]);
  }

  /** Look at one text without keeping anything. */
  scan(text) {
    const injection = findInjection(text);
    const confidential = search(CONFIDENTIAL, [plain(text)]);
    const values = this.find(text);
    let outcome = values.length ? "redacted" : "passed";
    if (injection.length || confidential.length) outcome = "flagged";
    if (this.isBlocked(injection)) outcome = "blocked";
    return { outcome, text: this.session().protect(text), values, injection, confidential };
  }
}
