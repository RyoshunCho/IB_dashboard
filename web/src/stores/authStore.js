import { create } from 'zustand';
import { api } from '../api';

const TOKEN_KEY = 'ib_dashboard_token';

function getStoredToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

function setStoredToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // ignore
  }
}

export const useAuthStore = create((set, get) => ({
  token: getStoredToken(),
  user: null,
  isLoading: true,
  error: null,

  setToken: (token) => {
    setStoredToken(token);
    set({ token, error: null });
  },

  clearAuth: () => {
    setStoredToken(null);
    set({ token: null, user: null, error: null });
  },

  login: async (username, password) => {
    set({ isLoading: true, error: null });
    try {
      const data = await api.login(username, password);
      if (data.success && data.token) {
        setStoredToken(data.token);
        set({ token: data.token, user: { username: data.username }, isLoading: false });
        return { success: true };
      }
      throw new Error(data.error || '登录失败');
    } catch (e) {
      set({ error: e.message, isLoading: false });
      return { success: false, error: e.message };
    }
  },

  register: async (username, password) => {
    set({ isLoading: true, error: null });
    try {
      const data = await api.register(username, password);
      if (data.success) {
        set({ isLoading: false });
        return { success: true };
      }
      throw new Error(data.error || '注册失败');
    } catch (e) {
      set({ error: e.message, isLoading: false });
      return { success: false, error: e.message };
    }
  },

  checkAuth: async () => {
    const token = getStoredToken();
    if (!token) {
      set({ isLoading: false, token: null, user: null });
      return;
    }
    set({ isLoading: true });
    try {
      const data = await api.me();
      if (data.authenticated) {
        set({ token, user: { username: data.username }, isLoading: false });
      } else {
        setStoredToken(null);
        set({ token: null, user: null, isLoading: false });
      }
    } catch {
      setStoredToken(null);
      set({ token: null, user: null, isLoading: false });
    }
  },
}));
