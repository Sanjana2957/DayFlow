import React, { useEffect, useState } from 'react';
import { Loader2, Save, Server } from 'lucide-react';
import AlertBanner from '../components/common/AlertBanner';
import LoadingSpinner from '../components/common/LoadingSpinner';
import { useAuth } from '../context/AuthContext';
import { extractApiError } from '../services/api';
import { fetchHealthStatus } from '../services/authService';
import { getUserProfile, updateUserProfile } from '../services/userService';
import { getUserPreferences, updateUserPreferences } from '../services/preferencesService';
import { COMMON_TIMEZONES } from '../utils/constants';
import { PERSONA_OPTIONS, isStudentPersona } from '../utils/personas';

const NOTIFICATION_CATEGORIES = [
  ['tasks', 'Tasks and deadlines'],
  ['appointments', 'Appointments'],
  ['schedule', 'Schedule updates'],
  ['goals', 'Goals and milestones'],
  ['habits', 'Habits and routines'],
  ['exams', 'Examinations'],
  ['study', 'Study sessions'],
  ['planner', 'AI planner recommendations'],
];

export default function Settings() {
  const { setUser } = useAuth();

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [health, setHealth] = useState(null);

  // Profile state
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [persona, setPersona] = useState('other');
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileMsg, setProfileMsg] = useState({ variant: '', text: '' });

  // Preferences state
  const [timezone, setTimezone] = useState('UTC');
  const [wakeUpTime, setWakeUpTime] = useState('07:00');
  const [sleepTime, setSleepTime] = useState('23:00');
  const [dailyWorkHours, setDailyWorkHours] = useState(8);
  const [breakMinutes, setBreakMinutes] = useState(15);
  const [notifEnabled, setNotifEnabled] = useState(true);
  const [deadlineReminders, setDeadlineReminders] = useState(true);
  const [breakReminders, setBreakReminders] = useState(true);
  const [dailySummary, setDailySummary] = useState(true);
  const [weeklySummary, setWeeklySummary] = useState(true);
  const [quietStart, setQuietStart] = useState('22:00');
  const [quietEnd, setQuietEnd] = useState('07:00');
  const [upcomingMinutes, setUpcomingMinutes] = useState(15);
  const [notificationCategories, setNotificationCategories] = useState(
    NOTIFICATION_CATEGORIES.map(([category]) => category),
  );
  const [prefsSaving, setPrefsSaving] = useState(false);
  const [prefsMsg, setPrefsMsg] = useState({ variant: '', text: '' });

  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError('');

    Promise.all([
      getUserProfile(),
      getUserPreferences(),
      fetchHealthStatus().catch(() => null),
    ])
      .then(([profile, prefs, healthData]) => {
        if (!active) return;
        setFullName(profile.full_name || '');
        setEmail(profile.email || '');
        setPersona(profile.persona || 'other');

        setTimezone(prefs.timezone || profile.timezone || 'UTC');
        setWakeUpTime(prefs.wake_up_time || '07:00');
        setSleepTime(prefs.sleep_time || '23:00');
        setDailyWorkHours(prefs.daily_work_hours ?? 8);
        setBreakMinutes(prefs.preferred_break_duration_minutes ?? 15);
        const np = prefs.notification_preferences || {};
        setNotifEnabled(np.enabled ?? true);
        setDeadlineReminders(np.deadline_reminders ?? true);
        setBreakReminders(np.break_reminders ?? true);
        setDailySummary(np.daily_summary ?? true);
        setWeeklySummary(np.weekly_summary ?? true);
        setQuietStart(np.quiet_hours_start || '22:00');
        setQuietEnd(np.quiet_hours_end || '07:00');
        setUpcomingMinutes(np.upcoming_task_minutes_before ?? 15);
        setNotificationCategories(np.categories ?? NOTIFICATION_CATEGORIES.map(([category]) => category));

        setHealth(healthData);
      })
      .catch((err) => {
        if (active) {
          setLoadError(extractApiError(err, 'Unable to load your profile and preferences.'));
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const handleProfileSave = async (e) => {
    e.preventDefault();
    setProfileMsg({ variant: '', text: '' });
    if (fullName.trim().length < 2) {
      setProfileMsg({ variant: 'error', text: 'Full name must be at least 2 characters.' });
      return;
    }

    setProfileSaving(true);
    try {
      const updated = await updateUserProfile({
        full_name: fullName.trim(),
        persona,
        timezone,
      });
      setUser(updated);
      setProfileMsg({ variant: 'success', text: 'Profile updated successfully.' });
    } catch (err) {
      setProfileMsg({ variant: 'error', text: extractApiError(err, 'Failed to update profile.') });
    } finally {
      setProfileSaving(false);
    }
  };

  const handlePreferencesSave = async (e) => {
    e.preventDefault();
    setPrefsMsg({ variant: '', text: '' });
    setPrefsSaving(true);
    try {
      await updateUserPreferences({
        timezone,
        wake_up_time: wakeUpTime,
        sleep_time: sleepTime,
        daily_work_hours: Number(dailyWorkHours),
        preferred_break_duration_minutes: Number(breakMinutes),
        notification_preferences: {
          enabled: notifEnabled,
          upcoming_task_minutes_before: Number(upcomingMinutes),
          deadline_reminders: deadlineReminders,
          break_reminders: breakReminders,
          daily_summary: dailySummary,
          weekly_summary: weeklySummary,
          quiet_hours_start: quietStart,
          quiet_hours_end: quietEnd,
          categories: notificationCategories,
        },
      });
      setPrefsMsg({ variant: 'success', text: 'Preferences saved successfully.' });
    } catch (err) {
      setPrefsMsg({
        variant: 'error',
        text: extractApiError(err, 'Failed to save preferences.'),
      });
    } finally {
      setPrefsSaving(false);
    }
  };

  if (loading) {
    return <LoadingSpinner label="Loading settings..." />;
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <AlertBanner variant="error" message={loadError} />

      {/* Backend Health Status */}
      {health && (
        <div className="planner-card flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 text-xs">
          <div className="flex items-center gap-2 text-slate-600">
            <Server className="h-4 w-4 text-slate-400" />
            <span>
              Backend API: <strong className="text-slate-800">{health.status}</strong> · DB:{' '}
              <strong className="text-slate-800">{health.database?.status || 'unknown'}</strong>
            </span>
          </div>
          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-medium text-slate-600">
            v{health.version}
          </span>
        </div>
      )}

      {/* Profile Settings */}
      <form onSubmit={handleProfileSave} className="planner-card p-6 sm:p-7 space-y-5">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Profile Settings</h2>
          <p className="text-sm text-slate-500">Manage your account identity and planner persona.</p>
        </div>

        <AlertBanner variant={profileMsg.variant} message={profileMsg.text} />

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="settings-fullname" className="planner-label">
              Full name
            </label>
            <input
              id="settings-fullname"
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="planner-input"
              required
            />
          </div>

          <div>
            <label htmlFor="settings-email" className="planner-label">
              Email address
            </label>
            <input
              id="settings-email"
              type="email"
              value={email}
              disabled
              className="planner-input"
            />
          </div>

          <div>
            <label htmlFor="settings-persona" className="planner-label">
              Profession or persona
            </label>
            <select
              id="settings-persona"
              value={persona}
              onChange={(e) => setPersona(e.target.value)}
              className="planner-input"
            >
              {PERSONA_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <label htmlFor="prefs-quiet-start" className="text-sm text-slate-700">
              Quiet hours start
              <input id="prefs-quiet-start" type="time" value={quietStart} onChange={(e) => setQuietStart(e.target.value)} className="planner-input mt-1" />
            </label>
            <label htmlFor="prefs-quiet-end" className="text-sm text-slate-700">
              Quiet hours end
              <input id="prefs-quiet-end" type="time" value={quietEnd} onChange={(e) => setQuietEnd(e.target.value)} className="planner-input mt-1" />
            </label>
          </div>
        </div>

        <div className="flex justify-end">
          <button type="submit" disabled={profileSaving} className="planner-btn-primary">
            {profileSaving ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Save className="h-4 w-4" />
            )}
            Update Profile
          </button>
        </div>
      </form>

      {/* Preferences */}
      <form onSubmit={handlePreferencesSave} className="planner-card p-6 sm:p-7 space-y-5">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Scheduling & Notification Preferences</h2>
          <p className="text-sm text-slate-500">
            These defaults guide your future schedules, break blocks, and reminders.
          </p>
        </div>

        <AlertBanner variant={prefsMsg.variant} message={prefsMsg.text} />

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <label htmlFor="prefs-timezone" className="planner-label">
              Timezone
            </label>
            <select
              id="prefs-timezone"
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
              className="planner-input"
            >
              {!COMMON_TIMEZONES.includes(timezone) && <option value={timezone}>{timezone}</option>}
              {COMMON_TIMEZONES.map((tz) => (
                <option key={tz} value={tz}>
                  {tz}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="prefs-wake" className="planner-label">
              Wake-up time
            </label>
            <input
              id="prefs-wake"
              type="time"
              value={wakeUpTime}
              onChange={(e) => setWakeUpTime(e.target.value)}
              className="planner-input"
            />
          </div>

          <div>
            <label htmlFor="prefs-sleep" className="planner-label">
              Sleep time
            </label>
            <input
              id="prefs-sleep"
              type="time"
              value={sleepTime}
              onChange={(e) => setSleepTime(e.target.value)}
              className="planner-input"
            />
          </div>

          <div>
            <label htmlFor="prefs-hours" className="planner-label">
              Daily available hours
            </label>
            <input
              id="prefs-hours"
              type="number"
              min="0.5"
              max="16"
              step="0.5"
              value={dailyWorkHours}
              onChange={(e) => setDailyWorkHours(e.target.value)}
              className="planner-input"
            />
          </div>

          <div>
            <label htmlFor="prefs-break" className="planner-label">
              Break duration (minutes)
            </label>
            <input
              id="prefs-break"
              type="number"
              min="5"
              max="120"
              step="5"
              value={breakMinutes}
              onChange={(e) => setBreakMinutes(e.target.value)}
              className="planner-input"
            />
          </div>

          <div>
            <label htmlFor="prefs-upcoming" className="planner-label">
              Reminder lead time (min)
            </label>
            <input
              id="prefs-upcoming"
              type="number"
              min="5"
              max="180"
              step="5"
              value={upcomingMinutes}
              onChange={(e) => setUpcomingMinutes(e.target.value)}
              className="planner-input"
            />
          </div>
        </div>

        <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-4 space-y-3">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Notifications
          </p>
          <div className="grid gap-3 sm:grid-cols-2">
            {[
              { id: 'notif-enabled', label: 'Enable notifications', checked: notifEnabled, setter: setNotifEnabled },
              { id: 'notif-deadlines', label: 'Deadline reminders', checked: deadlineReminders, setter: setDeadlineReminders },
              { id: 'notif-breaks', label: 'Break reminders', checked: breakReminders, setter: setBreakReminders },
              { id: 'notif-summary', label: 'Daily summary digest', checked: dailySummary, setter: setDailySummary },
              { id: 'notif-weekly', label: 'Weekly summary digest', checked: weeklySummary, setter: setWeeklySummary },
            ].map((item) => (
              <label key={item.id} htmlFor={item.id} className="flex items-center gap-2.5 text-sm text-slate-700 cursor-pointer">
                <input
                  id={item.id}
                  type="checkbox"
                  checked={item.checked}
                  onChange={(e) => item.setter(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                />
                <span>{item.label}</span>
              </label>
            ))}
          </div>
          <fieldset>
            <legend className="mb-2 text-sm font-medium text-slate-700">Reminder categories</legend>
            <div className="grid gap-2 sm:grid-cols-2">
              {NOTIFICATION_CATEGORIES
                .filter(([category]) => isStudentPersona({ persona }) || !['exams', 'study'].includes(category))
                .map(([category, label]) => (
                <label key={category} className="flex items-center gap-2.5 text-sm text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={notificationCategories.includes(category)}
                    onChange={(event) => {
                      setNotificationCategories((current) => (
                        event.target.checked
                          ? [...current, category]
                          : current.filter((entry) => entry !== category)
                      ));
                    }}
                    className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </fieldset>
        </div>

        <div className="flex justify-end">
          <button type="submit" disabled={prefsSaving} className="planner-btn-primary">
            {prefsSaving ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Save className="h-4 w-4" />
            )}
            Save Preferences
          </button>
        </div>
      </form>
    </div>
  );
}
