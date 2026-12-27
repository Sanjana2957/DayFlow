import React, { useEffect, useState } from 'react';
import { BarChart3, Download, Target, Clock3, CheckCircle2, CalendarDays } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import AlertBanner from '../components/common/AlertBanner';
import EmptyState from '../components/common/EmptyState';
import LoadingSpinner from '../components/common/LoadingSpinner';
import { useAuth } from '../context/AuthContext';
import { extractApiError } from '../services/api';
import { createReport, downloadReportCsv, getProductivityAnalytics } from '../services/analyticsService';
import { isStudentPersona } from '../utils/personas';

const iso = (d) => d.toISOString().slice(0, 10);

const TOOLTIP_STYLE = {
  borderRadius: 14,
  border: '1px solid var(--dashboard-border)',
  background: 'var(--dashboard-surface)',
  color: 'var(--dashboard-ink)',
  boxShadow: '0 12px 28px rgba(8, 13, 27, 0.24)',
};

export default function Analytics() {
  const { user } = useAuth();
  const studentProfile = isStudentPersona(user);
  const [startDate, setStartDate] = useState(() => {
    const d = new Date(); d.setDate(d.getDate() - 6); return iso(d);
  });
  const [endDate, setEndDate] = useState(() => iso(new Date()));
  const [period, setPeriod] = useState('week');
  const [compare, setCompare] = useState(true);
  const [data, setData] = useState(null);
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reportSaving, setReportSaving] = useState(false);
  const [exporting, setExporting] = useState(false);

  const load = async () => {
    if (endDate < startDate) {
      setError('End date must be on or after start date.');
      setLoading(false);
      return;
    }
    const rangeDays = Math.round((new Date(endDate) - new Date(startDate)) / 86400000);
    if (rangeDays > 366) {
      setError('Analytics range cannot exceed 366 days.');
      setLoading(false);
      return;
    }
    setLoading(true);
    setError('');
    try {
      setData(await getProductivityAnalytics(startDate, endDate, compare));
    } catch (err) {
      setError(extractApiError(err, 'Failed to load productivity analytics.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, [startDate, endDate, compare]);

  const setPreset = (value) => {
    setPeriod(value);
    const end = new Date();
    const start = new Date();
    if (value === 'day') start.setDate(end.getDate());
    if (value === 'week') start.setDate(end.getDate() - 6);
    if (value === 'month') start.setMonth(end.getMonth() - 1);
    setStartDate(iso(start));
    setEndDate(iso(end));
  };

  const generateReport = async () => {
    if (reportSaving) return;
    if (endDate < startDate) {
      setError('End date must be on or after start date.');
      return;
    }
    if (Math.round((new Date(endDate) - new Date(startDate)) / 86400000) > 366) {
      setError('Report range cannot exceed 366 days.');
      return;
    }
    setReportSaving(true);
    try {
      const reportType = period === 'day' ? 'daily' : period === 'month' ? 'monthly' : 'weekly';
      setReport(await createReport({ report_type: reportType, start_date: startDate, end_date: endDate, compare_previous: compare }));
    } catch (err) {
      setError(extractApiError(err, 'Failed to generate report.'));
    } finally {
      setReportSaving(false);
    }
  };

  const handleExport = async () => {
    if (exporting) return;
    if (endDate < startDate) {
      setError('End date must be on or after start date.');
      return;
    }
    if (Math.round((new Date(endDate) - new Date(startDate)) / 86400000) > 366) {
      setError('Report range cannot exceed 366 days.');
      return;
    }
    setExporting(true);
    try {
      const reportType = period === 'day' ? 'daily' : period === 'month' ? 'monthly' : 'weekly';
      await downloadReportCsv(reportType, startDate, endDate);
    } catch (err) {
      setError(extractApiError(err, 'Failed to export CSV report.'));
    } finally {
      setExporting(false);
    }
  };

  if (loading) return <LoadingSpinner label="Calculating productivity analytics..." />;

  const hasData = data && (
    data.tasks.created > 0 || data.goals.active > 0 || data.goals.completed > 0 ||
    data.habits.completed_checkins > 0 || (studentProfile && data.study?.completed_sessions > 0)
  );
  const chartData = data ? [
    { name: 'Created', value: data.tasks.created, fill: 'url(#analyticsBlue)' },
    { name: 'Completed', value: data.tasks.completed, fill: 'url(#analyticsTeal)' },
    { name: 'Overdue', value: data.tasks.overdue, fill: 'url(#analyticsMagenta)' },
  ] : [];

  const doughnutData = data ? [
    { name: 'Completed', value: Math.max(0, data.tasks.completed), color: '#10b9b0' },
    { name: 'Overdue', value: Math.max(0, data.tasks.overdue), color: '#c52a9b' },
    {
      name: 'Other',
      value: Math.max(0, data.tasks.created - data.tasks.completed - data.tasks.overdue),
      color: '#7955e8',
    },
  ].filter((item) => item.value > 0) : [];

  return (
    <div className="space-y-6">
      {error && <AlertBanner type="error" message={error} onDismiss={() => setError('')} />}
      <div className="planner-card flex flex-wrap items-end gap-3 p-5">
        <div>
          <span className="planner-label">Period</span>
          <div className="flex gap-1 rounded-full border border-slate-200 bg-slate-50 p-1">
            {[['day', 'Daily'], ['week', 'Weekly'], ['month', 'Monthly']].map(([id, label]) => (
              <button
                type="button"
                key={id}
                onClick={() => setPreset(id)}
                className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition-all ${
                  period === id
                    ? 'text-white shadow-sm'
                    : 'text-slate-600 hover:bg-slate-100'
                }`}
                style={period === id ? { background: 'linear-gradient(115deg, #10b9b0, #399bff, #7955e8)' } : undefined}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <label className="block">
          <span className="planner-label">Start</span>
          <input className="planner-input" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
        </label>
        <label className="block">
          <span className="planner-label">End</span>
          <input className="planner-input" type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
        </label>
        <label className="flex items-center gap-2 pb-2.5 text-sm text-slate-600 cursor-pointer">
          <input
            type="checkbox"
            checked={compare}
            onChange={(e) => setCompare(e.target.checked)}
            className="rounded border-slate-300 text-[#7955e8] focus:ring-[#399bff]"
          />
          Compare previous period
        </label>
        <button type="button" className="planner-btn-primary" onClick={generateReport} disabled={reportSaving}>
          <BarChart3 className="h-4 w-4" />
          {reportSaving ? 'Generating...' : 'Generate report'}
        </button>
        <button type="button" className="planner-btn-secondary" onClick={handleExport} disabled={exporting}>
          <Download className="h-4 w-4" />
          {exporting ? 'Exporting...' : 'Export CSV'}
        </button>
      </div>

      {!hasData ? (
        <EmptyState
          icon={BarChart3}
          title="No productivity data for this period"
          description={studentProfile
            ? 'Completed tasks, goal updates, habit check-ins, and study sessions from saved records will appear here.'
            : 'Completed tasks, goal updates, and habit check-ins from saved records will appear here.'}
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
            {[
              [CheckCircle2, 'Completion rate', `${data.tasks.completion_rate}%`, 'linear-gradient(135deg,#10b9b0,#20d5e8)'],
              [Clock3, 'Tracked time', `${Math.round(data.time.total_minutes / 60)}h`, 'linear-gradient(135deg,#399bff,#4820a8)'],
              [Target, 'Active goals', data.goals.active, 'linear-gradient(135deg,#7955e8,#c52a9b)'],
              [CalendarDays, 'Schedule adherence', `${data.schedule.adherence}%`, 'linear-gradient(135deg,#20d5e8,#399bff)'],
              [BarChart3, 'Habit consistency', `${data.habits.consistency}%`, 'linear-gradient(135deg,#10b9b0,#7955e8)'],
            ].map(([Icon, label, value, gradient]) => (
              <div key={label} className="planner-card-hover flex items-center gap-3.5 p-4">
                <div
                  className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl text-white shadow-sm"
                  style={{ background: gradient }}
                >
                  <Icon className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <p className="text-2xl font-bold tracking-tight text-slate-900">{value}</p>
                  <p className="truncate text-xs font-medium text-slate-500">{label}</p>
                </div>
              </div>
            ))}
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <div className="planner-card p-5 sm:p-6">
              <div className="mb-4">
                <p className="dashboard-eyebrow">TASK METRICS</p>
                <h2 className="mt-1 text-base font-bold text-slate-900">Task productivity</h2>
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} barSize={46}>
                    <defs>
                      <linearGradient id="analyticsBlue" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#20d5e8" />
                        <stop offset="100%" stopColor="#399bff" />
                      </linearGradient>
                      <linearGradient id="analyticsTeal" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#10b9b0" />
                        <stop offset="100%" stopColor="#0d9488" />
                      </linearGradient>
                      <linearGradient id="analyticsMagenta" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#c52a9b" />
                        <stop offset="100%" stopColor="#7955e8" />
                      </linearGradient>
                    </defs>
                    <CartesianGrid vertical={false} stroke="var(--dashboard-grid)" strokeDasharray="4 5" />
                    <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fill: 'var(--dashboard-muted)', fontSize: 12 }} />
                    <YAxis allowDecimals={false} axisLine={false} tickLine={false} tick={{ fill: 'var(--dashboard-muted)', fontSize: 12 }} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: 'rgba(121, 85, 232, 0.08)' }} />
                    <Bar dataKey="value" radius={[12, 12, 4, 4]}>
                      {chartData.map((entry) => (
                        <Cell key={entry.name} fill={entry.fill} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="planner-card p-5 sm:p-6">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div>
                  <p className="dashboard-eyebrow">OVERVIEW</p>
                  <h2 className="mt-1 text-base font-bold text-slate-900">Goal and activity summary</h2>
                </div>
                {doughnutData.length > 0 && (
                  <div className="h-20 w-20 shrink-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={doughnutData}
                          dataKey="value"
                          innerRadius={24}
                          outerRadius={36}
                          paddingAngle={3}
                          stroke="none"
                        >
                          {doughnutData.map((item) => (
                            <Cell key={item.name} fill={item.color} />
                          ))}
                        </Pie>
                        <Tooltip contentStyle={TOOLTIP_STYLE} />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
              <dl className="grid grid-cols-2 gap-3 text-sm">
                <div className="rounded-2xl bg-slate-50 p-3.5">
                  <dt className="text-xs font-medium text-slate-500">Tasks created</dt>
                  <dd className="mt-1 text-xl font-bold text-slate-900">{data.tasks.created}</dd>
                </div>
                <div className="rounded-2xl bg-slate-50 p-3.5">
                  <dt className="text-xs font-medium text-slate-500">Postponed</dt>
                  <dd className="mt-1 text-xl font-bold text-slate-900">{data.tasks.postponed}</dd>
                </div>
                <div className="rounded-2xl bg-slate-50 p-3.5">
                  <dt className="text-xs font-medium text-slate-500">Missed items</dt>
                  <dd className="mt-1 text-xl font-bold text-slate-900">{data.schedule.missed_items}</dd>
                </div>
                {studentProfile && (
                  <div className="rounded-2xl bg-slate-50 p-3.5">
                    <dt className="text-xs font-medium text-slate-500">Study minutes</dt>
                    <dd className="mt-1 text-xl font-bold text-slate-900">{data.study?.minutes || 0}</dd>
                  </div>
                )}
              </dl>
              {compare && (
                <p className="mt-4 text-sm text-slate-600">
                  Completion-rate change vs previous period:{' '}
                  <strong className="text-[#10b9b0]">
                    {data.comparison.completion_rate_change > 0 ? '+' : ''}
                    {data.comparison.completion_rate_change}%
                  </strong>
                </p>
              )}
            </div>
          </div>

          {studentProfile && (data.study?.completed_sessions > 0 || data.study?.upcoming_examinations?.length > 0) ? (
            <div className="planner-card p-5">
              <p className="dashboard-eyebrow">ACADEMIC INSIGHT</p>
              <h2 className="mt-1 mb-2 font-bold text-slate-900">Study integration</h2>
              <p className="text-sm text-slate-600">
                {data.study.minutes} study minutes · {data.study.completed_sessions} completed sessions ·{' '}
                {data.study.missed_sessions} missed · {data.study.syllabus_completion}% syllabus progress
              </p>
            </div>
          ) : null}
        </>
      )}

      {report && (
        <div className="planner-card p-5">
          <p className="dashboard-eyebrow">GENERATED REPORT</p>
          <h2 className="mt-1 font-bold capitalize text-slate-900">{report.report_type} report</h2>
          <p className="mt-1 text-sm text-slate-600">
            {report.sufficient_data
              ? `Measured records found for ${report.period.start_date} through ${report.period.end_date}.`
              : 'Insufficient data to produce a meaningful report.'}
          </p>
        </div>
      )}
    </div>
  );
}
