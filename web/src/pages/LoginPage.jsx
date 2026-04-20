import { useState } from 'react';
import { useAuthStore } from '../stores/authStore';

export default function LoginPage() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [message, setMessage] = useState('');

  const login = useAuthStore((s) => s.login);
  const isLoading = useAuthStore((s) => s.isLoading);

  async function handleSubmit(e) {
    e.preventDefault();
    setMessage('');

    if (!username.trim() || !password.trim()) {
      setMessage('请输入用户名和密码');
      return;
    }

    const res = await login(username.trim(), password);
    if (!res.success) {
      setMessage(res.error || '登录失败');
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#f5f5f5]">
      <div className="w-full max-w-sm rounded-2xl bg-white p-8 shadow-lg">
        <div className="mb-6 text-center">
          <img src="/logo.jpg" alt="logo" className="mx-auto mb-3 h-12 w-12 rounded-lg object-cover" />
          <h1 className="text-xl font-bold">IB Dashboard</h1>
          <p className="mt-1 text-sm text-[var(--gray)]">请登录您的账户</p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-sm font-medium text-[var(--dark)]">用户名</label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-lg border border-[var(--light-gray)] px-4 py-2 text-sm outline-none focus:border-black"
              placeholder="请输入用户名"
            />
          </div>

          <div>
            <label className="mb-1 block text-sm font-medium text-[var(--dark)]">密码</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-lg border border-[var(--light-gray)] px-4 py-2 text-sm outline-none focus:border-black"
              placeholder="请输入密码"
            />
          </div>

          {message && (
            <div className={`rounded-lg px-3 py-2 text-sm ${message.includes('成功') ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-700'}`}>
              {message}
            </div>
          )}

          <button
            type="submit"
            disabled={isLoading}
            className="w-full rounded-lg bg-black py-2.5 text-sm font-medium text-white transition hover:bg-gray-800 disabled:opacity-50"
          >
            {isLoading ? '处理中...' : '登录'}
          </button>
        </form>
      </div>
    </div>
  );
}
