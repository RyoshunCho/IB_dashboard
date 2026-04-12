import { create } from 'zustand';
import { api } from '../api';

export const useDashboardStore = create((set, get) => ({
  // Accounts
  accounts: [],
  currentAccount: 'combined',
  setCurrentAccount: (acc) => set({ currentAccount: acc }),

  // Data
  data: null,
  loading: false,
  error: null,
  tabLoading: {},
  loadedSlices: {},

  // UI State
  currentCurrency: 'BASE',
  setCurrentCurrency: (c) => set({ currentCurrency: c }),
  currentNavRange: 'navAll',
  setCurrentNavRange: (r) => set({ currentNavRange: r }),
  customNavStart: null,
  setCustomNavStart: (date) => set({ customNavStart: date }),
  customNavEnd: null,
  setCustomNavEnd: (date) => set({ customNavEnd: date }),
  activeTab: 'overview',
  setActiveTab: (t) => set({ activeTab: t }),

  // Settings visibility
  settingsOpen: false,
  toggleSettings: () => set((s) => ({ settingsOpen: !s.settingsOpen })),

  // Upload triggers (registered by Layout)
  uploadXmlFn: null,
  uploadFolderFn: null,
  registerUploadFns: (xmlFn, folderFn) => set({ uploadXmlFn: xmlFn, uploadFolderFn: folderFn }),
  triggerUploadXml: () => { const fn = get().uploadXmlFn; if (fn) fn(); },
  triggerUploadFolder: () => { const fn = get().uploadFolderFn; if (fn) fn(); },

  // FlexQuery sync state
  flexSyncLogs: [],
  loadFlexSyncLogs: async () => {
    try {
      const data = await api.flexSyncLogs();
      set({ flexSyncLogs: data.logs || [] });
    } catch (e) {
      // ignore
    }
  },

  // URL sync
  setStoreFromUrl: (account, tab) => {
    set({
      currentAccount: account,
      activeTab: tab,
    });
  },

  // Actions
  loadAccounts: async () => {
    const { accounts } = await api.accounts();
    set({ accounts });
    const current = get().currentAccount;
    if (!current || current === 'combined') {
      const def = accounts.find((a) => a.isDefault) || accounts[0];
      if (def) {
        set({ currentAccount: def.alias });
      } else {
        set({ currentAccount: 'combined' });
      }
    }
  },

  loadOverview: async (alias) => {
    const target = alias || get().currentAccount;
    set({ loading: true, error: null });
    try {
      const payload = await api.dashboardOverview(target);
      set((s) => ({
        data: { ...(s.data || {}), ...payload },
        loading: false,
        loadedSlices: { ...s.loadedSlices, overview: target }
      }));
    } catch (e) {
      set({ error: e.message, loading: false });
    }
  },

  loadTabData: async (tab, alias) => {
    const target = alias || get().currentAccount;
    const sliceMap = {
      overview: 'overview',
      positions: 'positions',
      performance: 'performance',
      details: 'details',
      changes: 'changes'
    };
    const sliceName = sliceMap[tab];
    if (!sliceName) return;

    const prevLoaded = get().loadedSlices;
    if (prevLoaded.overview && prevLoaded.overview !== target) {
      set({ data: null, loadedSlices: {} });
    }

    if (prevLoaded[sliceName] === target) return;

    set((s) => ({ tabLoading: { ...s.tabLoading, [tab]: true } }));
    try {
      let payload;
      if (tab === 'overview') {
        payload = await api.dashboardOverview(target);
      } else if (tab === 'positions') {
        payload = await api.dashboardPositions(target);
      } else if (tab === 'performance') {
        payload = await api.dashboardPerformance(target);
      } else if (tab === 'details') {
        payload = await api.dashboardDetails(target);
      } else if (tab === 'changes') {
        payload = await api.dashboardChanges(target);
      }
      set((s) => ({
        data: { ...(s.data || {}), ...payload },
        tabLoading: { ...s.tabLoading, [tab]: false },
        loadedSlices: { ...s.loadedSlices, [sliceName]: target }
      }));
    } catch (e) {
      set((s) => ({
        tabLoading: { ...s.tabLoading, [tab]: false },
        error: e.message
      }));
    }
  },

  switchAccount: (alias) => {
    set({ currentAccount: alias, data: null, loadedSlices: {}, error: null });
  },

  loadDashboard: async (alias) => {
    await get().loadOverview(alias);
  }
}));
