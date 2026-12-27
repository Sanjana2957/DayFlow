import api from './api';

export async function getProductivityAnalytics(startDate, endDate, comparePrevious = true) {
  const { data } = await api.get('/api/analytics/productivity', {
    params: { start_date: startDate, end_date: endDate, compare_previous: comparePrevious },
  });
  return data;
}

export async function createReport(payload) {
  const { data } = await api.post('/api/analytics/reports', payload);
  return data;
}

export async function downloadReportCsv(reportType, startDate, endDate) {
  const { data } = await api.get(`/api/analytics/reports/${reportType}/csv`, {
    params: { start_date: startDate, end_date: endDate },
    responseType: 'blob',
  });
  const blob = new Blob([data], { type: 'text/csv;charset=utf-8' });
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `${reportType}-report.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}
