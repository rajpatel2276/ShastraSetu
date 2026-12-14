import React, { createContext, useContext, useState, useEffect } from "react";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem("shastrasetu_user");
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [token, setToken] = useState(() => localStorage.getItem("shastrasetu_token") || "");
  const [loading, setLoading] = useState(Boolean(localStorage.getItem("shastrasetu_token")));

  useEffect(() => {
    if (!token) {
      setLoading(false);
      return;
    }
    fetch("/auth/me", {
      headers: { Authorization: `Bearer ${token}` }
    })
      .then((res) => (res.ok ? res.json() : Promise.reject()))
      .then((data) => {
        setUser(data.user);
        localStorage.setItem("shastrasetu_user", JSON.stringify(data.user));
      })
      .catch(() => {
        setToken("");
        setUser(null);
        localStorage.removeItem("shastrasetu_token");
        localStorage.removeItem("shastrasetu_user");
      })
      .finally(() => setLoading(false));
  }, [token]);

  const loginWithSession = (newToken, newUser) => {
    setToken(newToken);
    setUser(newUser);
    localStorage.setItem("shastrasetu_token", newToken);
    localStorage.setItem("shastrasetu_user", JSON.stringify(newUser));
  };

  const logout = () => {
    setToken("");
    setUser(null);
    localStorage.removeItem("shastrasetu_token");
    localStorage.removeItem("shastrasetu_user");
  };

  return (
    <AuthContext.Provider value={{ user, token, loading, loginWithSession, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);