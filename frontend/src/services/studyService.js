import api from './api';

export const listSubjects = async () => (await api.get('/api/study/subjects')).data;
export const createSubject = async (payload) => (await api.post('/api/study/subjects', payload)).data;
export const updateSubject = async (id, payload) => (await api.put(`/api/study/subjects/${id}`, payload)).data;
export const deleteSubject = async (id) => api.delete(`/api/study/subjects/${id}`);

export const listTopics = async (subjectId) => {
  const params = subjectId ? { subject_id: subjectId } : {};
  return (await api.get('/api/study/topics', { params })).data;
};
export const createTopic = async (payload) => (await api.post('/api/study/topics', payload)).data;
export const updateTopic = async (id, payload) => (await api.put(`/api/study/topics/${id}`, payload)).data;
export const deleteTopic = async (id) => api.delete(`/api/study/topics/${id}`);

export const listExaminations = async () => (await api.get('/api/study/examinations')).data;
export const createExamination = async (payload) => (await api.post('/api/study/examinations', payload)).data;
export const updateExamination = async (id, payload) => (await api.put(`/api/study/examinations/${id}`, payload)).data;
export const deleteExamination = async (id) => api.delete(`/api/study/examinations/${id}`);

export const listStudySessions = async () => (await api.get('/api/study/sessions')).data;
export const createStudySession = async (payload) => (await api.post('/api/study/sessions', payload)).data;
export const updateStudySession = async (id, payload) => (await api.put(`/api/study/sessions/${id}`, payload)).data;
export const deleteStudySession = async (id) => api.delete(`/api/study/sessions/${id}`);

export const listRevisions = async () => (await api.get('/api/study/revisions')).data;
export const createRevision = async (payload) => (await api.post('/api/study/revisions', payload)).data;
export const updateRevision = async (id, payload) => (await api.put(`/api/study/revisions/${id}`, payload)).data;
export const deleteRevision = async (id) => api.delete(`/api/study/revisions/${id}`);

export const previewStudySchedule = async (payload) => (await api.post('/api/study/schedule/preview', payload)).data;
export const applyStudySchedule = async (payload) => (await api.post('/api/study/schedule/apply', payload)).data;
export const adaptMissedStudySessions = async (fromDate) => {
  const params = fromDate ? { from_date: fromDate } : {};
  return (await api.get('/api/study/schedule/adapt-missed', { params })).data;
};
export const getStudyAnalytics = async () => (await api.get('/api/study/analytics')).data;
