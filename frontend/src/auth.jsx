import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { api, setSignedOutHandler } from "./api";

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }) {
  // undefined: still checking. null: signed out.
  const [user, setUser] = useState(undefined);
  const [config, setConfig] = useState(null);

  useEffect(() => {
    setSignedOutHandler(() => setUser(null));
    api("/api/auth/me").then((data) => setUser(data.user), () => setUser(null));
    api("/api/config").then(setConfig, () => {});
  }, []);

  const value = useMemo(
    () => ({
      user,
      config,
      setUser,
      updateUser: (changes) => setUser((current) => ({ ...current, ...changes })),
      logOut: async () => {
        await api("/api/auth/logout", { method: "POST" });
        setUser(null);
      },
    }),
    [user, config]
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
