export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

let onSignedOut = () => {};
export function setSignedOutHandler(handler) {
  onSignedOut = handler;
}

export async function api(path, { method = "GET", body } = {}) {
  let response;
  try {
    response = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: {
        "X-Safeguard-Client": "web",
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    // Wrong credentials on the login forms are also 401, and are not a lost session.
    if (response.status === 401 && !path.startsWith("/api/auth/")) onSignedOut();
    throw new ApiError(
      response.status,
      typeof data?.detail === "string" ? data.detail : "The server had a problem. Try again in a minute."
    );
  }
  return data;
}
