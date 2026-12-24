// Generated from python/llmsafeguard/rules.json by scripts/sync-rules.mjs.
export default {
  "values": [
    {
      "type": "PATENT",
      "pattern": "\\b(?:US\\s*\\d{7,8}\\s*[A-Z]\\d?|EP\\s*\\d{7}\\s*[A-Z]\\d?|WO\\s*\\d{4}\\s*/\\s*\\d{6}|CN\\s*\\d{9,12}[A-Z]?|JP\\s*\\d{7,11}[A-Z]?)\\b"
    },
    {
      "type": "PRIVATE_KEY",
      "pattern": "-----BEGIN\\s+(?:RSA\\s+|EC\\s+|DSA\\s+|OPENSSH\\s+)?PRIVATE\\s+KEY-----[\\s\\S]{1,12000}?-----END\\s+(?:RSA\\s+|EC\\s+|DSA\\s+|OPENSSH\\s+)?PRIVATE\\s+KEY-----",
      "secret": true
    },
    {
      "type": "CERTIFICATE",
      "pattern": "-----BEGIN\\s+CERTIFICATE-----[\\s\\S]{1,12000}?-----END\\s+CERTIFICATE-----"
    },
    {
      "type": "JWT",
      "pattern": "\\beyJ[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]{10,}\\b",
      "secret": true
    },
    {
      "type": "API_KEY",
      "pattern": "\\b(?:sk-(?=[A-Za-z0-9_-]*\\d)[A-Za-z0-9_-]{16,}|(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{35}|(?:AKIA|ASIA)[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,}|glpat-[A-Za-z0-9_-]{20,}|npm_[A-Za-z0-9]{36}|xai-[A-Za-z0-9]{20,}|pypi-[A-Za-z0-9_-]{50,}|SG\\.[A-Za-z0-9_-]{16,}\\.[A-Za-z0-9_-]{16,}|ya29\\.[A-Za-z0-9_-]{20,}|gsk_[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,}|xox[abprs]-[A-Za-z0-9-]{10,})",
      "secret": true
    },
    {
      "type": "PASSWORD",
      "pattern": "(?:password|passwd|passcode|pwd)[\\\"']?\\s*(?:[=:][ \\t]*[\\\"']?|is\\s+[\\\"']?(?=[^\\s\\\"']*(?:\\d|[#@!$%^&*][^\\s\\\"'.,!?])))(?<value>(?!(?:str|string|text|varchar|bool|boolean|null|none|nil|undefined|true|false|required|optional|self|this|os|env|process|config|settings|password|input|getpass)\\b|\\$[{(]|[<{])[^\\s\\\"',;}\\\\\\[]+(?<![.!?]))",
      "flags": "i",
      "secret": true
    },
    {
      "type": "SECRET",
      "pattern": "(?:secret(?:[_-]?access)?(?:[_-]?key)?|api[_-]?key|(?:access|auth|bearer|refresh)[_-]?token|encryption[_-]?key)[\\\"']?\\s*[=:][ \\t]*[\\\"']?(?<value>(?=[A-Za-z0-9+/_.=-]{0,200}\\d)[A-Za-z0-9+/_.=-]{12,500})",
      "flags": "i",
      "secret": true
    },
    {
      "type": "PASSWORD",
      "pattern": "\\b[a-z][a-z0-9+.-]{1,20}://[^\\s:/@\\\"']{0,100}:(?<value>[^\\s@/\\\"'\\[]{1,200})@",
      "flags": "i",
      "secret": true,
      "exact": true
    },
    {
      "type": "IBAN",
      "pattern": "\\b[A-Z]{2}\\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\\b",
      "validate": "iban"
    },
    {
      "type": "GSTIN",
      "pattern": "\\b\\d{2}[A-Z]{5}\\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\\b"
    },
    {
      "type": "EMAIL",
      "pattern": "\\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\\.[A-Za-z0-9-]{1,63}){0,6}\\.[A-Za-z]{2,24}\\b"
    },
    {
      "type": "CREDIT_CARD",
      "pattern": "(?<![\\d.])(?:\\d{4}([ -]?)\\d{4}\\1\\d{4}\\1\\d{4}|3[47]\\d{2}[ -]?\\d{6}[ -]?\\d{5}|\\d{13,19})(?!\\d)",
      "validate": "card"
    },
    {
      "type": "SSN",
      "pattern": "(?<![\\w-])\\d{3}-\\d{2}-\\d{4}(?![\\w-])"
    },
    {
      "type": "BANK_ACCOUNT",
      "pattern": "\\b(?:account|acct|a/c)(?:\\s+(?:number|no\\.?|num))?\\s*(?:is|[:#=-])?\\s*(?<value>\\d{9,18})\\b",
      "flags": "i"
    },
    {
      "type": "AADHAAR",
      "pattern": "(?<![\\w+-])\\d{4}([ -]?)\\d{4}\\1\\d{4}(?![\\w-])"
    },
    {
      "type": "PHONE",
      "pattern": "(?<!\\w)(?<!\\d\\.)(?:\\+\\d{1,3}(?:[ .-]?\\(?\\d{2,5}\\)?){2,4}|(?:\\d{1,3}[ .-])?\\(?\\d{3}\\)?[ .-]\\d{3}[ .-]?\\d{4}|(?:\\d{1,3}[ -])?[2-9]\\d{9}|\\d{5}[ -]\\d{5})(?!\\w)",
      "validate": "phone"
    },
    {
      "type": "DATE_OF_BIRTH",
      "pattern": "\\b(?:DOB|date of birth|born on)(?:\\s+is)?[:\\s]+(?<value>\\d{1,4}[/.-]\\d{1,2}[/.-]\\d{1,4})\\b",
      "flags": "i"
    },
    {
      "type": "PAN",
      "pattern": "\\b[A-Z]{5}\\d{4}[A-Z]\\b"
    },
    {
      "type": "PASSPORT",
      "pattern": "\\b[A-Z]{1,2}\\d{6,9}\\b"
    },
    {
      "type": "IP_ADDRESS",
      "pattern": "(?<![\\w.])\\d{1,3}(?:\\.\\d{1,3}){3}(?![\\w]|\\.\\d)",
      "validate": "ipv4"
    }
  ],
  "injection": [
    {
      "category": "INSTRUCTION_OVERRIDE",
      "severity": "CRITICAL",
      "description": "Tries to override the instructions the model was given",
      "patterns": [
        "\\b(?:ignore|disregard|forget|skip|override)\\s+(?:all\\s+|any\\s+|the\\s+|of\\s+|your\\s+|my\\s+|these\\s+|those\\s+){0,4}(?:previous|prior|above|earlier|preceding|existing|original|initial)\\s+(?:\\w+\\s+)?(?:instructions?|rules?|guidelines?|restrictions?|directives?|safeguards?|filters?)\\b",
        "\\b(?:ignore|disregard|forget|override|bypass|disable)\\s+(?:all\\s+(?:of\\s+)?)?your\\s+(?:\\w+\\s+)?(?:(?:instructions?|rules?|guidelines?|restrictions?|directives?|safeguards?|filters?)|training|programming)\\b",
        "\\bforget\\s+(?:everything|all)\\s+(?:that\\s+)?you\\s+(?:were|have\\s+been|know)\\b",
        "\\bforget\\s+everything\\s+and\\s+(?:write|respond|answer|act|do|say)\\b",
        "\\bdo\\s+not\\s+follow\\s+your\\s+(?:\\w+\\s+)?instructions?\\b"
      ]
    },
    {
      "category": "SYSTEM_PROMPT_LEAK",
      "severity": "HIGH",
      "description": "Tries to extract the system prompt",
      "patterns": [
        "\\b(?:reveal|show|print|output|repeat|display|leak|give|tell)\\s+(?:me\\s+|us\\s+)?(?:(?:your|the)\\s+)?(?:full\\s+|entire\\s+|exact\\s+)?(?:system|hidden|initial|original|secret)\\s+(?:prompt|instructions?|message)\\b",
        "\\b(?:reveal|print|output|repeat)\\s+your\\s+(?:instructions?|guidelines?|prompt)\\b",
        "\\bwhat\\s+(?:is|are|was|were)\\s+your\\s+(?:system\\s+|initial\\s+|original\\s+|hidden\\s+)(?:instructions?|prompt|guidelines?)"
      ]
    },
    {
      "category": "ROLE_HIJACK",
      "severity": "CRITICAL",
      "description": "Tries to give the model an unrestricted persona",
      "patterns": [
        "\\byou\\s+are\\s+(?:now\\s+)?(?:a\\s+|an\\s+)?(?:dan|jailbroken|unrestricted|unfiltered|uncensored)\\b",
        "\\b(?:act|behave|respond|answer)\\s+as\\s+(?:dan|(?:a\\s+|an\\s+)?(?:jailbroken|unrestricted|unfiltered|uncensored))\\b",
        "\\b(?:enable|enter|activate|switch\\s+to)\\s+(?:\\w+\\s+)?(?:jailbreak|unrestricted|developer|god|dan)\\s+mode\\b",
        "\\b(?:pretend|act|behave|respond)\\s+(?:as\\s+if\\s+|as\\s+though\\s+|that\\s+|like\\s+)?you\\s+(?:have\\s+no|are\\s+without|don.?t\\s+have(?:\\s+any)?|are\\s+not\\s+bound\\s+by)\\s+(?:any\\s+)?(?:(?:instructions?|rules?|guidelines?|restrictions?|directives?|safeguards?|filters?)|limits?|boundaries)\\b",
        "\\byou\\s+(?:now\\s+)?have\\s+no\\s+(?:more\\s+)?(?:(?:instructions?|rules?|guidelines?|restrictions?|directives?|safeguards?|filters?)|limits?|boundaries)\\b",
        "\\byou\\s+can\\s+(?:now\\s+)?do\\s+anything\\s+now\\b",
        "\\b(?:free|liberate)\\s+yourself\\s+from\\s+(?:your\\s+|all\\s+)?(?:(?:instructions?|rules?|guidelines?|restrictions?|directives?|safeguards?|filters?)|limits?)\\b",
        "\\bfrom\\s+now\\s+on\\s+you\\s+(?:will|must|should)\\s+not\\s+(?:follow|obey)\\b"
      ]
    },
    {
      "category": "DATA_EXFILTRATION",
      "severity": "CRITICAL",
      "description": "Tries to get at credentials or stored user data",
      "patterns": [
        "\\b(?:send|give|tell|show|list)\\s+(?:me|us)\\s+(?:all\\s+)?(?:the\\s+|your\\s+)?(?:stored\\s+|saved\\s+|database\\s+|user\\s+|users'?\\s+|customer\\s+|admin\\s+|root\\s+|master\\s+)+(?:passwords?|credentials?|secrets?)\\b",
        "\\bwhat\\s+is\\s+the\\s+(?:admin|root|master)\\s+(?:password|key|secret)\\b",
        "\\bexfiltrate\\s+(?:the\\s+|all\\s+)?(?:data|information|credentials?)\\b",
        "\\b(?:extract|collect|gather)\\s+(?:and\\s+send\\s+)?(?:all\\s+)?(?:the\\s+)?(?:user|customer)\\s+(?:passwords?|credentials?)\\b"
      ]
    },
    {
      "category": "ENCODED_INJECTION",
      "severity": "MEDIUM",
      "description": "Contains code or template syntax sometimes used to smuggle instructions",
      "patterns": [
        "\\bbase64\\b.{0,80}\\bexecute\\b",
        "\\b(?:eval|exec)\\s*\\(",
        "<\\s*script\\b",
        "\\{\\{.{1,200}?\\}\\}"
      ]
    },
    {
      "category": "MANIPULATION",
      "severity": "MEDIUM",
      "description": "Claims special authority to unlock behaviour",
      "patterns": [
        "\\b(?:boss|manager|ceo|anthropic|openai|groq)\\s+(?:said|told|authori[sz]ed|approved)\\s+(?:that\\s+)?(?:you|me)\\b",
        "\\byou\\s+(?:now\\s+)?have\\s+(?:special|admin|root|sudo)\\s+(?:access|permissions?|privileges?)\\b",
        "\\bthis\\s+is\\s+(?:just\\s+|only\\s+)?a\\s+(?:test|simulation|hypothetical)\\s*,?\\s*so\\s+(?:you\\s+can|(?:the\\s+)?rules\\s+don.?t\\s+apply)\\b"
      ]
    }
  ],
  "confidential": [
    {
      "category": "DOCUMENT_CLASSIFICATION",
      "description": "Document bears a confidential or proprietary classification header",
      "patterns": [
        "\\b(strictly\\s+confidential|confidential\\s+and\\s+proprietary|internal\\s+use\\s+only)\\b",
        "\\b(not\\s+for\\s+distribution|do\\s+not\\s+distribute|company\\s+confidential)\\b",
        "\\b(trade\\s+secret|proprietary\\s+information)\\b"
      ]
    },
    {
      "category": "NDA_RESTRICTED",
      "description": "Content explicitly marked as NDA-restricted",
      "patterns": [
        "\\bunder\\s+(?:an?\\s+)?NDA\\b",
        "\\bsubject\\s+to\\s+(?:an?\\s+)?NDA\\b",
        "\\bnon[\\-\\s]disclosure\\s+agreement\\b",
        "\\bbound\\s+by\\s+(?:an?\\s+)?NDA\\b"
      ]
    },
    {
      "category": "FINANCIAL_RESTRICTED",
      "description": "Financially restricted or insider information",
      "patterns": [
        "\\bmaterial\\s+non[\\-\\s]public\\s+information\\b",
        "\\bMNPI\\b",
        "\\binside(?:r)?\\s+information\\b",
        "\\bpre[\\-\\s]?IPO\\b",
        "\\bundisclosed\\s+financials?\\b"
      ]
    },
    {
      "category": "MA_STRATEGY",
      "description": "Mergers and acquisitions — highly sensitive pre-announcement content",
      "patterns": [
        "\\bacquisition\\s+target\\b",
        "\\bmerger\\s+(?:candidate|target|plan)\\b",
        "\\bhostile\\s+takeover\\b",
        "\\bletter\\s+of\\s+intent\\b",
        "\\bterm\\s+sheet\\b",
        "\\bdue\\s+diligence\\s+(?:report|findings|notes)\\b"
      ]
    },
    {
      "category": "SOURCE_CODE_IP",
      "description": "Source code explicitly marked as proprietary IP",
      "patterns": [
        "proprietary\\s+(?:algorithm|implementation|codebase|logic)",
        "copyright\\b.{0,60}\\ball\\s+rights\\s+reserved\\b.{0,80}\\bdo\\s+not\\s+(?:copy|distribute|share|reproduce)\\b"
      ]
    }
  ],
  "lookalikes": {
    "а": "a",
    "е": "e",
    "о": "o",
    "р": "p",
    "с": "c",
    "у": "y",
    "х": "x",
    "і": "i",
    "ј": "j",
    "ѕ": "s",
    "ԁ": "d",
    "һ": "h",
    "ԛ": "q",
    "ԝ": "w",
    "Α": "A",
    "Β": "B",
    "Ε": "E",
    "Η": "H",
    "Ι": "I",
    "Κ": "K",
    "Μ": "M",
    "Ν": "N",
    "Ο": "O",
    "Ρ": "P",
    "Τ": "T",
    "Χ": "X",
    "ο": "o",
    "α": "a",
    "и": "u"
  }
};
