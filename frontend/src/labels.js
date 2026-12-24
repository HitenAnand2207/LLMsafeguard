const LABELS = {
  EMAIL: "Email", PHONE: "Phone", PHONE_NUMBER: "Phone number", SSN: "SSN", CREDIT_CARD: "Card number",
  AADHAAR: "Aadhaar", API_KEY: "API key", IP: "IP address", IP_ADDRESS: "IP address", DOB: "Birth date",
  DATE_OF_BIRTH: "Birth date", PASSPORT: "Passport", PAN: "PAN", PAN_CARD: "PAN", BANK_ACCOUNT: "Bank account",
  PASSWORD: "Password", PATENT: "Patent", PATENT_NUMBER: "Patent number", PRIVATE_KEY: "Private key",
  CERTIFICATE: "Certificate", TLS_CERTIFICATE: "Certificate", JWT: "Access token", JWT_TOKEN: "Access token",
  INSTRUCTION_OVERRIDE: "Instruction override", SYSTEM_PROMPT_LEAK: "System prompt extraction",
  ROLE_HIJACK: "Role hijack", DATA_EXFILTRATION: "Data extraction", ENCODED_INJECTION: "Code or template syntax",
  MANIPULATION: "Claimed authority", DOCUMENT_CLASSIFICATION: "Confidential marking", NDA_RESTRICTED: "NDA material",
  FINANCIAL_RESTRICTED: "Insider financials", MA_STRATEGY: "Merger or acquisition", SOURCE_CODE_IP: "Proprietary code",
};
export const label = (type) => LABELS[type] || type.toLowerCase().replaceAll("_", " ");

export const OUTCOMES = {
  passed: { name: "Passed", meaning: "Nothing sensitive found" },
  redacted: { name: "Redacted", meaning: "Private data removed" },
  flagged: { name: "Flagged", meaning: "Allowed, but worth a look" },
  blocked: { name: "Blocked", meaning: "Stopped before the model" },
};

export function when(seconds) {
  const age = Date.now() / 1000 - seconds;
  if (age < 60) return "Just now";
  if (age < 3600) return `${Math.floor(age / 60)} min ago`;
  if (age < 86400) return `${Math.floor(age / 3600)} h ago`;
  return new Date(seconds * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}
export const fullDate = (seconds) =>
  new Date(seconds * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
