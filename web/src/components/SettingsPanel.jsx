import { useEffect, useState, useRef } from 'react';
import { useDashboardStore } from '../stores/dashboardStore';
import { api } from '../api';

export default function SettingsPanel() {
  const settingsOpen = useDashboardStore((s) => s.settingsOpen);
  const toggleSettings = useDashboardStore((s) => s.toggleSettings);

  // FlexQuery settings
  const [token, setToken] = useState('');
  const [queryId, setQueryId] = useState('');
  const [autoSync, setAutoSync] = useState(false);
  const [syncIntervalMinutes, setSyncIntervalMinutes] = useState(30);
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState('');

  // Manual sync state
  const [manualStatus, setManualStatus] = useState('idle'); // idle | running | done | failed
  const [manualMessage, setManualMessage] = useState('');
  const manualTimerRef = useRef(null);

  // Market data settings
  const [marketSources, setMarketSources] = useState(['finnhub', 'yahoo', 'webull', 'tradier']);
  const [marketFinnhub, setMarketFinnhub] = useState({ enabled: true, api_key: '' });
  const [marketYahoo, setMarketYahoo] = useState({ enabled: true, api_key: '' });
  const [marketWebull, setMarketWebull] = useState({ enabled: true, api_key: '' });
  const [marketTradier, setMarketTradier] = useState({ enabled: false, api_key: '' });
  const [marketPolygon, setMarketPolygon] = useState({ enabled: false, api_key: '' });
  const [marketAlpaca, setMarketAlpaca] = useState({ enabled: false, api_key: '' });
  const [marketUpdateInterval, setMarketUpdateInterval] = useState(30);
  const [marketStatus, setMarketStatus] = useState('idle'); // idle | running | done | failed
  const [marketMessage, setMarketMessage] = useState('');
  const marketTimerRef = useRef(null);
  const [testStatus, setTestStatus] = useState({}); // { finnhub: { status, message }, ... }

  // Webull login state
  const [webullLoggedIn, setWebullLoggedIn] = useState(false);

  const [logs, setLogs] = useState([]);

  const formatIntervalLabel = (minutes) => {
    if (minutes < 60) return `每 ${minutes} 分钟`;
    if (minutes === 60) return '每 1 小时';
    if (minutes < 1440) return `每 ${minutes / 60} 小时`;
    return '每 24 小时';
  };

  useEffect(() => {
    if (!settingsOpen) return;
    api.settingsGet().then((data) => {
      setToken(data.token || '');
      setQueryId(data.query_id || '');
      setAutoSync(data.auto_sync || false);
      setSyncIntervalMinutes(data.sync_interval_minutes || 30);
    }).catch(() => {});
    api.marketSettingsGet().then((data) => {
      setMarketSources(data.sources || ['finnhub', 'yahoo']);
      setMarketFinnhub(data.finnhub || { enabled: true, api_key: '' });
      setMarketYahoo(data.yahoo || { enabled: true, api_key: '' });
      setMarketWebull(data.webull || { enabled: true, api_key: '' });
      setMarketTradier(data.tradier || { enabled: false, api_key: '' });
      setMarketPolygon(data.polygon || { enabled: false, api_key: '' });
      setMarketAlpaca(data.alpaca || { enabled: false, api_key: '' });
      setMarketUpdateInterval(data.update_interval_minutes || 30);
    }).catch(() => {});
    loadLogs();
    return () => {
      if (manualTimerRef.current) clearInterval(manualTimerRef.current);
    };
  }, [settingsOpen]);

  const loadLogs = async () => {
    try {
      const data = await api.flexSyncLogs();
      setLogs(data.logs || []);
    } catch (e) {
      // ignore
    }
  };

  // ------------------------------------------------------------------
  // FlexQuery handlers
  // ------------------------------------------------------------------
  const handleSave = async () => {
    setSaving(true);
    setSaveMessage('');
    try {
      await api.settingsSave({ token, query_id: queryId, auto_sync: autoSync, sync_interval_minutes: syncIntervalMinutes });
      setSaveMessage('保存成功');
    } catch (e) {
      setSaveMessage(`保存失败: ${e.message}`);
    } finally {
      setSaving(false);
    }
  };

  const handleSync = async () => {
    if (!token || !queryId) return;
    setManualStatus('running');
    setManualMessage('正在启动同步...');
    if (manualTimerRef.current) clearInterval(manualTimerRef.current);
    try {
      const { jobId } = await api.flexSync();
      manualTimerRef.current = setInterval(async () => {
        try {
          const data = await api.flexSyncStatus(jobId);
          const job = data.job;
          if (job.status === 'done') {
            clearInterval(manualTimerRef.current);
            setManualStatus('done');
            setManualMessage(job.message || '同步完成');
            loadLogs();
          } else if (job.status === 'failed') {
            clearInterval(manualTimerRef.current);
            setManualStatus('failed');
            setManualMessage(job.message || '同步失败');
            loadLogs();
          } else if (job.status === 'running') {
            setManualMessage(job.message || '同步中...');
          }
        } catch (e) {
          // keep polling
        }
      }, 1500);
    } catch (e) {
      setManualStatus('failed');
      setManualMessage(e.message || '启动同步失败');
    }
  };

  const handlePauseAuto = async () => {
    setSaving(true);
    setSaveMessage('');
    try {
      await api.settingsSave({ token, query_id: queryId, auto_sync: false, sync_interval_minutes: syncIntervalMinutes });
      setAutoSync(false);
      setSaveMessage('已暂停自动同步');
    } catch (e) {
      setSaveMessage(`暂停失败: ${e.message}`);
    } finally {
      setSaving(false);
    }
  };

  const handleEnableAuto = async () => {
    setSaving(true);
    setSaveMessage('');
    try {
      await api.settingsSave({ token, query_id: queryId, auto_sync: true, sync_interval_minutes: syncIntervalMinutes });
      setAutoSync(true);
      setSaveMessage('已开启自动同步');
    } catch (e) {
      setSaveMessage(`开启失败: ${e.message}`);
    } finally {
      setSaving(false);
    }
  };

  // ------------------------------------------------------------------
  // Market data handlers
  // ------------------------------------------------------------------
  const toggleMarketSource = (src) => {
    setMarketSources((prev) => {
      const exists = prev.includes(src);
      if (exists) {
        return prev.filter((s) => s !== src);
      }
      return [...prev, src];
    });
  };

  const moveMarketSource = (src, direction) => {
    setMarketSources((prev) => {
      const idx = prev.indexOf(src);
      if (idx === -1) return prev;
      const next = [...prev];
      if (direction === 'up' && idx > 0) {
        [next[idx], next[idx - 1]] = [next[idx - 1], next[idx]];
      } else if (direction === 'down' && idx < next.length - 1) {
        [next[idx], next[idx + 1]] = [next[idx + 1], next[idx]];
      }
      return next;
    });
  };

  const handleSaveMarket = async () => {
    setSaving(true);
    setMarketMessage('');
    try {
      await api.marketSettingsSave({
        sources: marketSources,
        update_interval_minutes: marketUpdateInterval,
        finnhub: marketFinnhub,
        yahoo: marketYahoo,
        webull: marketWebull,
        tradier: marketTradier,
        polygon: marketPolygon,
        alpaca: marketAlpaca,
      });
      setMarketMessage('市场数据源保存成功');
    } catch (e) {
      setMarketMessage(`保存失败: ${e.message}`);
    } finally {
      setSaving(false);
    }
  };

  const handleUpdateMarket = async () => {
    setMarketStatus('running');
    setMarketMessage('正在刷新股价...');
    if (marketTimerRef.current) clearInterval(marketTimerRef.current);
    try {
      const { jobId } = await api.marketUpdate();
      marketTimerRef.current = setInterval(async () => {
        try {
          const data = await api.marketUpdateStatus(jobId);
          const job = data.job;
          if (job.status === 'done') {
            clearInterval(marketTimerRef.current);
            setMarketStatus('done');
            setMarketMessage('股价刷新完成，请稍后查看最新净值');
          } else if (job.status === 'failed') {
            clearInterval(marketTimerRef.current);
            setMarketStatus('failed');
            setMarketMessage(job.message || '刷新失败');
          }
        } catch (e) {
          // keep polling
        }
      }, 1500);
    } catch (e) {
      setMarketStatus('failed');
      setMarketMessage(e.message || '启动刷新失败');
    }
  };



  const handleTestMarket = async (source, apiKey) => {
    setTestStatus((prev) => ({ ...prev, [source]: { status: 'running', message: '测试中...' } }));
    try {
      const data = await api.marketTest(source, apiKey);
      if (data.success) {
        setTestStatus((prev) => ({ ...prev, [source]: { status: 'success', message: `✓ 连通成功 AAPL=${data.price}` } }));
      } else {
        setTestStatus((prev) => ({ ...prev, [source]: { status: 'error', message: `✗ ${data.error || '测试失败'}` } }));
      }
    } catch (e) {
      setTestStatus((prev) => ({ ...prev, [source]: { status: 'error', message: `✗ ${e.message || '网络错误'}` } }));
    }
  };

  const handleTestYahooOption = async () => {
    setTestStatus((prev) => ({ ...prev, yahoo_option: { status: 'running', message: '测试中...' } }));
    try {
      const data = await api.marketTestYahooOption();
      if (data.success) {
        setTestStatus((prev) => ({ ...prev, yahoo_option: { status: 'success', message: `✓ 期权测试成功 ${data.sample}=${data.price}` } }));
      } else {
        setTestStatus((prev) => ({ ...prev, yahoo_option: { status: 'error', message: `✗ ${data.error || '测试失败'}` } }));
      }
    } catch (e) {
      setTestStatus((prev) => ({ ...prev, yahoo_option: { status: 'error', message: `✗ ${e.message || '网络错误'}` } }));
    }
  };

  if (!settingsOpen) return null;

  return (
    <div className="fixed inset-0 z-[100] flex justify-end bg-black/30">
      <div className="h-full w-full max-w-md overflow-y-auto bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-[var(--light-gray)] px-6 py-4">
          <div className="text-lg font-semibold">设置</div>
          <button onClick={toggleSettings} className="text-2xl text-[var(--gray)] hover:text-black">×</button>
        </div>

        <div className="space-y-6 p-6">
          {/* 手动同步 */}
          <div className="rounded-xl border border-[var(--light-gray)] p-4">
            <div className="mb-3 text-base font-semibold">手动同步</div>
            <div className="mb-3 text-sm">
              {manualStatus === 'running' ? (
                <span className="inline-flex items-center gap-1.5 font-medium text-blue-600">
                  <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-blue-600" />
                  {manualMessage || '同步中...'}
                </span>
              ) : manualStatus === 'done' ? (
                <span className="font-medium text-green-600">✓ {manualMessage || '同步完成'}</span>
              ) : manualStatus === 'failed' ? (
                <span className="font-medium text-red-600">✗ {manualMessage || '同步失败'}</span>
              ) : (
                <span className="text-[var(--gray)]">当前空闲，可点击立即同步拉取最新数据</span>
              )}
            </div>
            <button
              onClick={handleSync}
              disabled={manualStatus === 'running' || !token || !queryId}
              className="w-full rounded-lg border border-black px-4 py-2 text-sm font-medium hover:bg-black hover:text-white disabled:opacity-50"
            >
              {manualStatus === 'running' ? '同步中...' : '立即同步'}
            </button>
          </div>

          {/* 自动同步配置 */}
          <div className="rounded-xl border border-[var(--light-gray)] p-4">
            <div className="mb-3 text-base font-semibold">自动同步配置</div>
            <div className="mb-3 text-sm">
              {autoSync ? (
                <span className="text-green-600">
                  自动同步已开启 · {formatIntervalLabel(syncIntervalMinutes)}
                </span>
              ) : (
                <span className="text-[var(--gray)]">自动同步已暂停</span>
              )}
            </div>
            <div className="space-y-4">
              <div>
                <label className="mb-1 block text-sm text-[var(--gray)]">Query ID</label>
                <input
                  type="text"
                  value={queryId}
                  onChange={(e) => setQueryId(e.target.value)}
                  placeholder="例如 5800d4ba..."
                  className="w-full rounded-lg border border-[var(--light-gray)] px-3 py-2 text-sm outline-none focus:border-black"
                />
              </div>
              <div>
                <label className="mb-1 block text-sm text-[var(--gray)]">Token</label>
                <input
                  type="text"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  placeholder="粘贴你的 Flex Web Service Token"
                  className="w-full rounded-lg border border-[var(--light-gray)] px-3 py-2 text-sm outline-none focus:border-black"
                />
              </div>
              <div>
                <label className="mb-1 block text-sm text-[var(--gray)]">同步间隔（分钟）</label>
                <input
                  type="number"
                  min={5}
                  max={1440}
                  step={1}
                  value={syncIntervalMinutes}
                  onChange={(e) => {
                    let v = Number(e.target.value);
                    if (Number.isNaN(v)) v = 10;
                    if (v < 5) v = 5;
                    if (v > 1440) v = 1440;
                    setSyncIntervalMinutes(v);
                  }}
                  disabled={!autoSync}
                  className="w-full rounded-lg border border-[var(--light-gray)] px-3 py-2 text-sm outline-none focus:border-black disabled:opacity-50"
                />
                <p className="mt-1 text-xs text-[var(--gray)]">范围 5~1440 分钟，当前约 {formatIntervalLabel(syncIntervalMinutes)}</p>
              </div>
              <div className="flex items-center gap-2">
                <input
                  id="autoSync"
                  type="checkbox"
                  checked={autoSync}
                  onChange={(e) => setAutoSync(e.target.checked)}
                  className="h-4 w-4"
                />
                <label htmlFor="autoSync" className="text-sm">启用自动同步</label>
              </div>
              <div className="flex gap-2">
                <button
                  onClick={handleSave}
                  disabled={saving}
                  className="flex-1 rounded-lg bg-black px-4 py-2 text-sm font-medium text-white hover:bg-gray-800 disabled:opacity-50"
                >
                  {saving ? '保存中...' : '保存设置'}
                </button>
                {autoSync ? (
                  <button
                    onClick={handlePauseAuto}
                    disabled={saving}
                    className="flex-1 rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-100 disabled:opacity-40"
                  >
                    暂停自动同步
                  </button>
                ) : (
                  <button
                    onClick={handleEnableAuto}
                    disabled={saving || !token || !queryId}
                    className="flex-1 rounded-lg border border-green-200 bg-green-50 px-4 py-2 text-sm font-medium text-green-700 hover:bg-green-100 disabled:opacity-40"
                  >
                    开启自动同步
                  </button>
                )}
              </div>
              {saveMessage && (
                <div className={`text-sm ${saveMessage.includes('失败') ? 'text-red-600' : 'text-green-600'}`}>{saveMessage}</div>
              )}
            </div>
          </div>

          {/* 市场数据源配置 */}
          <div className="rounded-xl border border-[var(--light-gray)] p-4">
            <div className="mb-3 text-base font-semibold">市场数据源配置</div>
            <p className="mb-3 text-xs text-[var(--gray)]">用于刷新持仓的最新股价，从而更新首页净值。系统会按下方优先级顺序尝试各数据源。</p>

            <div className="mb-4 space-y-3">
              {/* Finnhub */}
              <div className="rounded-lg border border-[var(--lighter-gray)] p-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <input
                      id="src_finnhub"
                      type="checkbox"
                      checked={marketSources.includes('finnhub')}
                      onChange={() => toggleMarketSource('finnhub')}
                      className="h-4 w-4"
                    />
                    <label htmlFor="src_finnhub" className="text-sm font-medium">Finnhub</label>
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => moveMarketSource('finnhub', 'up')}
                      disabled={marketSources.indexOf('finnhub') <= 0}
                      className="rounded border border-[var(--light-gray)] px-2 py-0.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-40"
                    >▲</button>
                    <button
                      onClick={() => moveMarketSource('finnhub', 'down')}
                      disabled={marketSources.indexOf('finnhub') >= marketSources.length - 1 || marketSources.indexOf('finnhub') === -1}
                      className="rounded border border-[var(--light-gray)] px-2 py-0.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-40"
                    >▼</button>
                  </div>
                </div>
                <div className="mt-2 flex items-center gap-2">
                  <input
                    type="text"
                    value={marketFinnhub.api_key || ''}
                    onChange={(e) => setMarketFinnhub((s) => ({ ...s, api_key: e.target.value }))}
                    placeholder="Finnhub API Key（免费 60 calls/min）"
                    className="flex-1 rounded border border-[var(--light-gray)] px-2 py-1.5 text-xs outline-none focus:border-black"
                  />
                  <button
                    onClick={() => handleTestMarket('finnhub', marketFinnhub.api_key || '')}
                    disabled={testStatus['finnhub']?.status === 'running'}
                    className="rounded border border-[var(--light-gray)] px-3 py-1.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-50"
                  >{testStatus['finnhub']?.status === 'running' ? '测试中...' : '测试连接'}</button>
                </div>
                {testStatus['finnhub']?.status && (
                  <div className={`mt-1.5 text-xs ${testStatus['finnhub'].status === 'success' ? 'text-green-600' : testStatus['finnhub'].status === 'error' ? 'text-red-600' : 'text-blue-600'}`}>
                    {testStatus['finnhub'].message}
                  </div>
                )}
              </div>

              {/* Yahoo Finance */}
              <div className="rounded-lg border border-[var(--lighter-gray)] p-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <input
                      id="src_yahoo"
                      type="checkbox"
                      checked={marketSources.includes('yahoo')}
                      onChange={() => toggleMarketSource('yahoo')}
                      className="h-4 w-4"
                    />
                    <label htmlFor="src_yahoo" className="text-sm font-medium">Yahoo Finance</label>
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => moveMarketSource('yahoo', 'up')}
                      disabled={marketSources.indexOf('yahoo') <= 0}
                      className="rounded border border-[var(--light-gray)] px-2 py-0.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-40"
                    >▲</button>
                    <button
                      onClick={() => moveMarketSource('yahoo', 'down')}
                      disabled={marketSources.indexOf('yahoo') >= marketSources.length - 1 || marketSources.indexOf('yahoo') === -1}
                      className="rounded border border-[var(--light-gray)] px-2 py-0.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-40"
                    >▼</button>
                  </div>
                </div>
                <div className="mt-2 flex items-center justify-between gap-2">
                  <p className="text-xs text-[var(--gray)]">完全免费，无需 API Key，通过 yfinance 库获取</p>
                  <button
                    onClick={() => handleTestMarket('yahoo', '')}
                    disabled={testStatus['yahoo']?.status === 'running'}
                    className="rounded border border-[var(--light-gray)] px-3 py-1.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-50"
                  >{testStatus['yahoo']?.status === 'running' ? '测试中...' : '测试连接'}</button>
                </div>
                {testStatus['yahoo']?.status && (
                  <div className={`mt-1.5 text-xs ${testStatus['yahoo'].status === 'success' ? 'text-green-600' : testStatus['yahoo'].status === 'error' ? 'text-red-600' : 'text-blue-600'}`}>
                    {testStatus['yahoo'].message}
                  </div>
                )}
                <div className="mt-2 flex items-center justify-between gap-2">
                  <p className="text-xs text-[var(--gray)]">支持期权实时行情（IB 格式自动映射）</p>
                  <button
                    onClick={handleTestYahooOption}
                    disabled={testStatus['yahoo_option']?.status === 'running'}
                    className="rounded border border-[var(--light-gray)] px-3 py-1.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-50"
                  >{testStatus['yahoo_option']?.status === 'running' ? '测试中...' : '测试期权'}</button>
                </div>
                {testStatus['yahoo_option']?.status && (
                  <div className={`mt-1.5 text-xs ${testStatus['yahoo_option'].status === 'success' ? 'text-green-600' : testStatus['yahoo_option'].status === 'error' ? 'text-red-600' : 'text-blue-600'}`}>
                    {testStatus['yahoo_option'].message}
                  </div>
                )}
              </div>

              {/* Webull */}
              <div className="rounded-lg border border-[var(--lighter-gray)] p-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <input
                      id="src_webull"
                      type="checkbox"
                      checked={marketSources.includes('webull')}
                      onChange={() => toggleMarketSource('webull')}
                      className="h-4 w-4"
                    />
                    <label htmlFor="src_webull" className="text-sm font-medium">Webull</label>
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => moveMarketSource('webull', 'up')}
                      disabled={marketSources.indexOf('webull') <= 0}
                      className="rounded border border-[var(--light-gray)] px-2 py-0.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-40"
                    >▲</button>
                    <button
                      onClick={() => moveMarketSource('webull', 'down')}
                      disabled={marketSources.indexOf('webull') >= marketSources.length - 1 || marketSources.indexOf('webull') === -1}
                      className="rounded border border-[var(--light-gray)] px-2 py-0.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-40"
                    >▼</button>
                  </div>
                </div>
                <div className="mt-2 flex items-center justify-between gap-2">
                  <p className="text-xs text-[var(--gray)]">美股实时行情，无需 API Key，通过 webull 库获取</p>
                  <button
                    onClick={() => handleTestMarket('webull', '')}
                    disabled={testStatus['webull']?.status === 'running'}
                    className="rounded border border-[var(--light-gray)] px-3 py-1.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-50"
                  >{testStatus['webull']?.status === 'running' ? '测试中...' : '测试连接'}</button>
                </div>
                {testStatus['webull']?.status && (
                  <div className={`mt-1.5 text-xs ${testStatus['webull'].status === 'success' ? 'text-green-600' : testStatus['webull'].status === 'error' ? 'text-red-600' : 'text-blue-600'}`}>
                    {testStatus['webull'].message}
                  </div>
                )}

              </div>

              {/* Tradier */}
              <div className="rounded-lg border border-[var(--lighter-gray)] p-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <input
                      id="src_tradier"
                      type="checkbox"
                      checked={marketSources.includes('tradier')}
                      onChange={() => toggleMarketSource('tradier')}
                      className="h-4 w-4"
                    />
                    <label htmlFor="src_tradier" className="text-sm font-medium">Tradier</label>
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => moveMarketSource('tradier', 'up')}
                      disabled={marketSources.indexOf('tradier') <= 0}
                      className="rounded border border-[var(--light-gray)] px-2 py-0.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-40"
                    >▲</button>
                    <button
                      onClick={() => moveMarketSource('tradier', 'down')}
                      disabled={marketSources.indexOf('tradier') >= marketSources.length - 1 || marketSources.indexOf('tradier') === -1}
                      className="rounded border border-[var(--light-gray)] px-2 py-0.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-40"
                    >▼</button>
                  </div>
                </div>
                <div className="mt-2 flex items-center gap-2">
                  <input
                    type="text"
                    value={marketTradier.api_key || ''}
                    onChange={(e) => setMarketTradier((s) => ({ ...s, api_key: e.target.value }))}
                    placeholder="Tradier Access Token（支持美股/ETF/期权实时数据）"
                    className="flex-1 rounded border border-[var(--light-gray)] px-2 py-1.5 text-xs outline-none focus:border-black"
                  />
                  <button
                    onClick={() => handleTestMarket('tradier', marketTradier.api_key || '')}
                    disabled={testStatus['tradier']?.status === 'running'}
                    className="rounded border border-[var(--light-gray)] px-3 py-1.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-50"
                  >{testStatus['tradier']?.status === 'running' ? '测试中...' : '测试连接'}</button>
                </div>
                {testStatus['tradier']?.status && (
                  <div className={`mt-1.5 text-xs ${testStatus['tradier'].status === 'success' ? 'text-green-600' : testStatus['tradier'].status === 'error' ? 'text-red-600' : 'text-blue-600'}`}>
                    {testStatus['tradier'].message}
                  </div>
                )}
              </div>

              {/* Polygon */}
              <div className="rounded-lg border border-[var(--lighter-gray)] p-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <input
                      id="src_polygon"
                      type="checkbox"
                      checked={marketSources.includes('polygon')}
                      onChange={() => toggleMarketSource('polygon')}
                      className="h-4 w-4"
                    />
                    <label htmlFor="src_polygon" className="text-sm font-medium">Polygon</label>
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => moveMarketSource('polygon', 'up')}
                      disabled={marketSources.indexOf('polygon') <= 0}
                      className="rounded border border-[var(--light-gray)] px-2 py-0.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-40"
                    >▲</button>
                    <button
                      onClick={() => moveMarketSource('polygon', 'down')}
                      disabled={marketSources.indexOf('polygon') >= marketSources.length - 1 || marketSources.indexOf('polygon') === -1}
                      className="rounded border border-[var(--light-gray)] px-2 py-0.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-40"
                    >▼</button>
                  </div>
                </div>
                <div className="mt-2 flex items-center gap-2">
                  <input
                    type="text"
                    value={marketPolygon.api_key || ''}
                    onChange={(e) => setMarketPolygon((s) => ({ ...s, api_key: e.target.value }))}
                    placeholder="Polygon API Key"
                    className="flex-1 rounded border border-[var(--light-gray)] px-2 py-1.5 text-xs outline-none focus:border-black"
                  />
                  <button
                    onClick={() => handleTestMarket('polygon', marketPolygon.api_key || '')}
                    disabled={testStatus['polygon']?.status === 'running'}
                    className="rounded border border-[var(--light-gray)] px-3 py-1.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-50"
                  >{testStatus['polygon']?.status === 'running' ? '测试中...' : '测试连接'}</button>
                </div>
                {testStatus['polygon']?.status && (
                  <div className={`mt-1.5 text-xs ${testStatus['polygon'].status === 'success' ? 'text-green-600' : testStatus['polygon'].status === 'error' ? 'text-red-600' : 'text-blue-600'}`}>
                    {testStatus['polygon'].message}
                  </div>
                )}
              </div>

              {/* Alpaca */}
              <div className="rounded-lg border border-[var(--lighter-gray)] p-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <input
                      id="src_alpaca"
                      type="checkbox"
                      checked={marketSources.includes('alpaca')}
                      onChange={() => toggleMarketSource('alpaca')}
                      className="h-4 w-4"
                    />
                    <label htmlFor="src_alpaca" className="text-sm font-medium">Alpaca</label>
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => moveMarketSource('alpaca', 'up')}
                      disabled={marketSources.indexOf('alpaca') <= 0}
                      className="rounded border border-[var(--light-gray)] px-2 py-0.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-40"
                    >▲</button>
                    <button
                      onClick={() => moveMarketSource('alpaca', 'down')}
                      disabled={marketSources.indexOf('alpaca') >= marketSources.length - 1 || marketSources.indexOf('alpaca') === -1}
                      className="rounded border border-[var(--light-gray)] px-2 py-0.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-40"
                    >▼</button>
                  </div>
                </div>
                <div className="mt-2 flex items-center gap-2">
                  <input
                    type="text"
                    value={marketAlpaca.api_key || ''}
                    onChange={(e) => setMarketAlpaca((s) => ({ ...s, api_key: e.target.value }))}
                    placeholder="PKID:SECRET（用冒号分隔）"
                    className="flex-1 rounded border border-[var(--light-gray)] px-2 py-1.5 text-xs outline-none focus:border-black"
                  />
                  <button
                    onClick={() => handleTestMarket('alpaca', marketAlpaca.api_key || '')}
                    disabled={testStatus['alpaca']?.status === 'running'}
                    className="rounded border border-[var(--light-gray)] px-3 py-1.5 text-xs hover:bg-[var(--lighter-gray)] disabled:opacity-50"
                  >{testStatus['alpaca']?.status === 'running' ? '测试中...' : '测试连接'}</button>
                </div>
                {testStatus['alpaca']?.status && (
                  <div className={`mt-1.5 text-xs ${testStatus['alpaca'].status === 'success' ? 'text-green-600' : testStatus['alpaca'].status === 'error' ? 'text-red-600' : 'text-blue-600'}`}>
                    {testStatus['alpaca'].message}
                  </div>
                )}
              </div>
            </div>

            <div className="mb-3 flex items-center gap-3">
              <label className="text-sm text-[var(--gray)]">自动刷新间隔（分钟）</label>
              <input
                type="number"
                min={5}
                max={1440}
                step={1}
                value={marketUpdateInterval}
                onChange={(e) => {
                  let v = Number(e.target.value);
                  if (Number.isNaN(v)) v = 10;
                  if (v < 5) v = 5;
                  if (v > 1440) v = 1440;
                  setMarketUpdateInterval(v);
                }}
                className="w-24 rounded border border-[var(--light-gray)] px-2 py-1 text-sm outline-none focus:border-black"
              />
            </div>
            <div className="flex gap-2">
              <button
                onClick={handleSaveMarket}
                disabled={saving}
                className="flex-1 rounded-lg bg-black px-4 py-2 text-sm font-medium text-white hover:bg-gray-800 disabled:opacity-50"
              >
                {saving ? '保存中...' : '保存数据源'}
              </button>
              <button
                onClick={handleUpdateMarket}
                disabled={marketStatus === 'running'}
                className="flex-1 rounded-lg border border-black px-4 py-2 text-sm font-medium hover:bg-black hover:text-white disabled:opacity-50"
              >
                {marketStatus === 'running' ? '刷新中...' : '立即刷新股价'}
              </button>
            </div>
            <div className="mt-2 text-sm">
              {marketStatus === 'running' ? (
                <span className="inline-flex items-center gap-1.5 font-medium text-blue-600">
                  <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-blue-600" />
                  {marketMessage || '刷新中...'}
                </span>
              ) : marketStatus === 'done' ? (
                <span className="font-medium text-green-600">✓ {marketMessage}</span>
              ) : marketStatus === 'failed' ? (
                <span className="font-medium text-red-600">✗ {marketMessage}</span>
              ) : null}
            </div>
          </div>

          {/* 最近同步记录 */}
          <div className="rounded-xl border border-[var(--light-gray)] p-4">
            <div className="mb-3 text-base font-semibold">最近同步记录</div>
            <div className="max-h-64 space-y-2 overflow-auto">
              {logs.length === 0 && <div className="text-sm text-[var(--gray)]">暂无记录</div>}
              {logs.map((log) => (
                <div key={log.id} className="rounded-lg border border-[var(--lighter-gray)] p-3 text-sm">
                  <div className="flex items-center justify-between">
                    <span className={`font-medium ${
                      log.status === 'done' ? 'text-green-600' :
                      log.status === 'failed' ? 'text-red-600' :
                      'text-blue-600'
                    }`}>{log.status}</span>
                    <span className="text-xs text-[var(--gray)]">{log.created_at ? new Date(log.created_at).toLocaleString('zh-CN') : ''}</span>
                  </div>
                  <div className="mt-1 text-xs text-[var(--gray)]">{log.message}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
