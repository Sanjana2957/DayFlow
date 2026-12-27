import React, { useCallback, useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  BarChart3,
  Bell,
  BookOpen,
  Calendar,
  CalendarClock,
  CheckSquare,
  CircleAlert,
  ChevronLeft,
  ChevronRight,
  Clock3,
  CheckCircle2,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Pencil,
  Search,
  Settings,
  Sparkles,
  Sun,
  Target,
  Trash2,
  User,
  X,
} from 'lucide-react';
import BrandLogo from '../common/BrandLogo';
import { useAuth } from '../../context/AuthContext';
import { getInitials } from '../../utils/constants';
import {
  getNotificationPath,
  listNotifications,
  markNotificationRead,
  NOTIFICATIONS_UPDATED_EVENT,
  TASK_ACTIVITY_EVENT,
} from '../../services/notificationService';
import { API_BASE_URL } from '../../services/api';
import { isStudentPersona } from '../../utils/personas';

const TOAST_SEEN_STORAGE_KEY = 'planner-toast-notification-ids';
const toastSeenFallback = new Set();

async function claimNotificationToast(notificationId) {
  const claim = () => {
    try {
      const parsed = JSON.parse(window.localStorage.getItem(TOAST_SEEN_STORAGE_KEY) || '[]');
      const saved = Array.isArray(parsed) ? parsed : [];
      if (saved.includes(notificationId)) return false;
      window.localStorage.setItem(
        TOAST_SEEN_STORAGE_KEY,
        JSON.stringify([...saved.slice(-199), notificationId])
      );
      return true;
    } catch {
      if (toastSeenFallback.has(notificationId)) return false;
      toastSeenFallback.add(notificationId);
      return true;
    }
  };
  if (typeof navigator !== 'undefined' && navigator.locks?.request) {
    return navigator.locks.request(`planner-toast-${notificationId}`, claim);
  }
  return claim();
}

function notificationToast(item) {
  const title = String(item.title || '').toLowerCase();
  const kind = title.includes('overdue') ? 'overdue' : (
    title.includes('due today') || title.includes('deadline') || title.includes('starting soon')
      ? 'due'
      : 'reminder'
  );
  return { id: item.id, kind, title: item.title, message: item.message };
}

function toastIcon(kind) {
  if (kind === 'created') return CheckCircle2;
  if (kind === 'completed') return CheckCircle2;
  if (kind === 'updated') return Pencil;
  if (kind === 'rescheduled') return CalendarClock;
  if (kind === 'deleted') return Trash2;
  if (kind === 'overdue') return CircleAlert;
  if (kind === 'due') return Clock3;
  return Bell;
}

function ToastCard({ toast, onDismiss }) {
  const Icon = toastIcon(toast.kind);
  useEffect(() => {
    const timer = window.setTimeout(() => onDismiss(toast.id), 5500);
    return () => window.clearTimeout(timer);
  }, [onDismiss, toast.id]);

  return (
    <div className={`app-toast app-toast-${toast.kind}`} role="status">
      <span className="app-toast-icon" aria-hidden="true"><Icon size={18} /></span>
      <div className="app-toast-copy">
        <p className="app-toast-title">{toast.title}</p>
        <p className="app-toast-message">{toast.message}</p>
      </div>
      <button
        type="button"
        className="app-toast-dismiss"
        onClick={() => onDismiss(toast.id)}
        aria-label="Dismiss notification"
      >
        <X size={16} />
      </button>
    </div>
  );
}

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/tasks', label: 'My Tasks', icon: CheckSquare },
  { to: '/calendar', label: 'Calendar', icon: Calendar },
  { to: '/ai-planner', label: 'AI Planner', icon: Sparkles },
  { to: '/goals', label: 'Goals & Habits', icon: Target },
  { to: '/study-planner', label: 'Study Planner', icon: BookOpen },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/notifications', label: 'Notifications', icon: Bell },
  { to: '/settings', label: 'Settings', icon: Settings },
];

const PAGE_TITLES = {
  '/dashboard': 'Dashboard',
  '/tasks': 'My Tasks',
  '/calendar': 'Calendar & Schedule',
  '/ai-planner': 'AI Planner',
  '/goals': 'Goals & Habits',
  '/study-planner': 'Study Planner',
  '/analytics': 'Productivity Analytics',
  '/notifications': 'Notifications',
  '/settings': 'Profile & Settings',
};

export default function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [notificationMenuOpen, setNotificationMenuOpen] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [toasts, setToasts] = useState([]);
  const [theme, setTheme] = useState(() => {
    try {
      return window.localStorage.getItem('planner-theme') === 'dark' ? 'dark' : 'light';
    } catch {
      return 'light';
    }
  });
  const [globalSearch, setGlobalSearch] = useState('');

  const pageTitle = PAGE_TITLES[location.pathname] || 'Workspace';

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem('planner-theme', theme);
    } catch {
      // Theme remains active for this page view when storage is unavailable.
    }
  }, [theme]);

  useEffect(() => {
    let active = true;
    let requestInFlight = false;
    let refreshQueued = false;
    let hasLoadedNotifications = false;
    let lastPollStartedAt = Date.now();
    const pushToast = (toast) => {
      setToasts((current) => [...current, toast].slice(-4));
    };
    const refreshNotifications = async () => {
      if (!active) return;
      if (requestInFlight) {
        refreshQueued = true;
        return;
      }
      requestInFlight = true;
      const pollStartedAt = Date.now();
      const previousPollAt = lastPollStartedAt;
      lastPollStartedAt = pollStartedAt;
      try {
        const data = await listNotifications(false);
        if (!active) return;
        const items = data.items || [];
        setNotifications(items.slice(0, 5));
        setUnreadCount(data.unread_count || 0);
        for (const item of items) {
          const createdAt = new Date(item.created_at || '').getTime();
          const scheduledAt = new Date(item.scheduled_for || item.created_at || '').getTime();
          const newlyCreatedAndDue = createdAt >= pollStartedAt - 10 * 60 * 1000
            && scheduledAt <= pollStartedAt;
          const becameDueSinceLastPoll = hasLoadedNotifications
            && scheduledAt > previousPollAt
            && scheduledAt <= pollStartedAt;
          if (
            item.is_read
            || item.metadata?.task_event_type
            || !Number.isFinite(scheduledAt)
            || scheduledAt > pollStartedAt
            || (!newlyCreatedAndDue && !becameDueSinceLastPoll)
          ) {
            continue;
          }
          if (await claimNotificationToast(item.id)) {
            pushToast(notificationToast(item));
          }
        }
        hasLoadedNotifications = true;
      } catch (error) {
        console.error('Failed to refresh notification badge.', error);
      } finally {
        requestInFlight = false;
        if (active && refreshQueued) {
          refreshQueued = false;
          window.setTimeout(refreshNotifications, 0);
        }
      }
    };
    const handleTaskActivity = (event) => {
      const activity = event.detail;
      if (!activity?.title || !activity?.message) return;
      pushToast({
        id: `task-${Date.now()}-${Math.random().toString(36).slice(2)}`,
        kind: activity.kind || 'updated',
        title: activity.title,
        message: activity.message,
      });
    };
    const handleVisibility = () => {
      if (document.visibilityState === 'visible') refreshNotifications();
    };
    refreshNotifications();
    const pollTimer = window.setInterval(() => {
      if (document.visibilityState === 'visible') refreshNotifications();
    }, 15000);
    window.addEventListener(NOTIFICATIONS_UPDATED_EVENT, refreshNotifications);
    window.addEventListener(TASK_ACTIVITY_EVENT, handleTaskActivity);
    window.addEventListener('focus', refreshNotifications);
    window.addEventListener('storage', refreshNotifications);
    document.addEventListener('visibilitychange', handleVisibility);
    return () => {
      active = false;
      window.clearInterval(pollTimer);
      window.removeEventListener(NOTIFICATIONS_UPDATED_EVENT, refreshNotifications);
      window.removeEventListener(TASK_ACTIVITY_EVENT, handleTaskActivity);
      window.removeEventListener('focus', refreshNotifications);
      window.removeEventListener('storage', refreshNotifications);
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [location.pathname, user?.persona]);

  const dismissToast = useCallback((toastId) => {
    setToasts((current) => current.filter((toast) => toast.id !== toastId));
  }, []);

  const openNotification = async (item) => {
    setNotificationMenuOpen(false);
    if (!item.is_read) {
      try {
        await markNotificationRead(item.id);
      } catch (error) {
        console.error('Failed to mark notification as read.', error);
      }
    }
    navigate(getNotificationPath(item));
  };

  const handleLogout = () => {
    logout();
    navigate('/login', { replace: true });
  };

  const handleGlobalSearch = (event) => {
    event.preventDefault();
    const query = globalSearch.trim();
    if (!query) return;
    navigate(`/tasks?search=${encodeURIComponent(query)}`);
    setGlobalSearch('');
  };

  const visibleNavItems = NAV_ITEMS.filter(
    (item) => item.to !== '/study-planner' || isStudentPersona(user),
  );

  const renderNavLinks = (isMobile = false) => (
    <nav className="flex-1 space-y-1 px-3 py-4 overflow-y-auto" aria-label="Main navigation">
      {visibleNavItems.map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.to}
            to={item.to}
            onClick={() => isMobile && setMobileOpen(false)}
            title={collapsed && !isMobile ? item.label : undefined}
            className={({ isActive }) =>
              `group flex items-center gap-3 rounded-full px-3.5 py-2.5 text-sm font-medium transition-all duration-150 ${
                isActive
                  ? 'app-nav-active'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            {(!collapsed || isMobile) && (
              <>
                <span className="truncate flex-1">{item.label}</span>
              </>
            )}
          </NavLink>
        );
      })}
    </nav>
  );

  return (
    <div className={`app-shell min-h-screen flex ${theme === 'dark' ? 'theme-dark' : ''}`}>
      {/* Desktop Sidebar */}
      <aside
        className={`app-sidebar sticky top-0 hidden h-screen lg:flex lg:flex-col lg:shrink-0 border-r border-slate-200/80 bg-white transition-all duration-200 ${
          collapsed ? 'lg:w-[72px]' : 'lg:w-64'
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-200/80 px-4">
          <BrandLogo compact={collapsed} inverted={theme === 'dark'} />
          <button
            type="button"
            onClick={() => setCollapsed((prev) => !prev)}
            className="rounded-full p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700 transition-colors"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        {renderNavLinks(false)}

        <div className="border-t border-slate-200/80 p-3">
          <button
            type="button"
            onClick={handleLogout}
            className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-red-50 hover:text-red-700 transition-colors"
            title={collapsed ? 'Sign out' : undefined}
          >
            <LogOut className="h-4 w-4 shrink-0" aria-hidden="true" />
            {!collapsed && <span>Sign out</span>}
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-900/40 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="app-sidebar relative z-10 flex w-72 max-w-[85vw] flex-col bg-white shadow-xl">
            <div className="flex h-16 items-center justify-between border-b border-slate-200/80 px-4">
              <BrandLogo inverted={theme === 'dark'} />
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="rounded-full p-1.5 text-slate-500 hover:bg-slate-100"
                aria-label="Close navigation menu"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {renderNavLinks(true)}
            <div className="border-t border-slate-200/80 p-3">
              <button
                type="button"
                onClick={handleLogout}
                className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-red-50 hover:text-red-700 transition-colors"
              >
                <LogOut className="h-4 w-4 shrink-0" />
                <span>Sign out</span>
              </button>
            </div>
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="app-topbar sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-slate-200/80 bg-white/90 px-4 backdrop-blur-sm sm:px-6 lg:px-8">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <h1 className="truncate text-lg font-semibold tracking-tight text-slate-900">
              {pageTitle}
            </h1>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            <form onSubmit={handleGlobalSearch} className="app-search hidden sm:flex">
              <Search size={16} aria-hidden="true" />
              <input
                type="search"
                value={globalSearch}
                onChange={(event) => setGlobalSearch(event.target.value)}
                placeholder="Search tasks..."
                aria-label="Search tasks"
              />
              <kbd>↵</kbd>
            </form>
            <a className="app-top-link hidden md:inline-flex" href={`${API_BASE_URL.replace(/\/api\/?$/, '')}/docs`} target="_blank" rel="noreferrer">
              Documentation
            </a>
            <button
              type="button"
              className="app-theme-toggle"
              onClick={() => setTheme((current) => current === 'dark' ? 'light' : 'dark')}
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
              title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
            >
              {theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}
            </button>
            {/* Notification Bell */}
            <button
              type="button"
              onClick={() => setNotificationMenuOpen((prev) => !prev)}
              className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-800 transition-colors"
              aria-label="View notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[9px] font-bold text-white">
                  {unreadCount > 99 ? '99+' : unreadCount}
                </span>
              )}
            </button>

            {notificationMenuOpen && (
              <div className="absolute right-20 top-14 z-40 w-80 max-w-[calc(100vw-2rem)] rounded-xl border border-slate-200 bg-white shadow-lg">
                <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
                  <span className="text-sm font-semibold text-slate-900">Notifications</span>
                  <button type="button" onClick={() => { setNotificationMenuOpen(false); navigate('/notifications'); }} className="text-xs font-medium text-brand-600">
                    View all
                  </button>
                </div>
                {notifications.length === 0 ? (
                  <p className="px-4 py-6 text-center text-sm text-slate-500">No notifications yet</p>
                ) : (
                  notifications.map((item) => (
                    <button
                      type="button"
                      key={item.id}
                      onClick={() => openNotification(item)}
                      className={`block w-full border-b border-slate-50 px-4 py-3 text-left last:border-0 ${item.is_read ? '' : 'bg-brand-50'}`}
                    >
                      <span className="block truncate text-sm font-medium text-slate-900">{item.title}</span>
                      <span className="mt-0.5 block truncate text-xs text-slate-500">{item.message}</span>
                    </button>
                  ))
                )}
              </div>
            )}

            {/* Profile Menu */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setProfileMenuOpen((prev) => !prev)}
                className="flex items-center gap-2 rounded-full border border-slate-200/80 bg-white px-2.5 py-1.5 text-sm hover:bg-slate-50 transition-colors"
                aria-haspopup="menu"
                aria-expanded={profileMenuOpen}
              >
                <span
                  className="flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold text-white"
                  style={{ background: 'linear-gradient(135deg, #10b9b0 0%, #399bff 48%, #7955e8 100%)' }}
                >
                  {getInitials(user?.full_name)}
                </span>
                <span className="hidden sm:block max-w-[120px] truncate font-medium text-slate-700">
                  {user?.full_name || 'Account'}
                </span>
              </button>

              {profileMenuOpen && (
                <>
                  <div
                    className="fixed inset-0 z-10"
                    onClick={() => setProfileMenuOpen(false)}
                    aria-hidden="true"
                  />
                  <div
                    role="menu"
                    className="absolute right-0 z-20 mt-2 w-56 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg"
                  >
                    <div className="border-b border-slate-100 px-3 py-2">
                      <p className="truncate text-sm font-medium text-slate-900">
                        {user?.full_name}
                      </p>
                      <p className="truncate text-xs text-slate-500">{user?.email}</p>
                    </div>
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setProfileMenuOpen(false);
                        navigate('/settings');
                      }}
                      className="mt-1 flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-slate-700 hover:bg-slate-100"
                    >
                      <User className="h-4 w-4 text-slate-400" />
                      Profile & Settings
                    </button>
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setProfileMenuOpen(false);
                        handleLogout();
                      }}
                      className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-red-600 hover:bg-red-50"
                    >
                      <LogOut className="h-4 w-4" />
                      Sign out
                    </button>
                  </div>
                </>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 min-w-0">
          <Outlet />
        </main>
      </div>
      <div className="app-toast-stack" aria-live="polite" aria-relevant="additions">
        {toasts.map((toast) => (
          <ToastCard key={toast.id} toast={toast} onDismiss={dismissToast} />
        ))}
      </div>
    </div>
  );
}
