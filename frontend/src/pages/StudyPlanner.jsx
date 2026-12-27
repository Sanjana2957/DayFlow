import React, { useCallback, useEffect, useState } from 'react';
import { BookOpen, CalendarDays, CheckCircle2, Clock3, Plus, RefreshCw, Trash2 } from 'lucide-react';
import AlertBanner from '../components/common/AlertBanner';
import EmptyState from '../components/common/EmptyState';
import LoadingSpinner from '../components/common/LoadingSpinner';
import { extractApiError } from '../services/api';
import {
  adaptMissedStudySessions,
  applyStudySchedule,
  createExamination,
  createRevision,
  createSubject,
  createTopic,
  deleteExamination,
  deleteSubject,
  deleteTopic,
  listExaminations,
  listRevisions,
  listSubjects,
  listTopics,
  previewStudySchedule,
  updateRevision,
  updateTopic,
} from '../services/studyService';

const today = () => new Date().toISOString().slice(0, 10);

export default function StudyPlanner() {
  const [tab, setTab] = useState('subjects');
  const [subjects, setSubjects] = useState([]);
  const [topics, setTopics] = useState([]);
  const [exams, setExams] = useState([]);
  const [revisions, setRevisions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');
  const [subjectForm, setSubjectForm] = useState({ name: '', description: '', difficulty: 'Medium', confidence: 50, priority: 'Medium', color: '#4F46E5' });
  const [topicForm, setTopicForm] = useState({ subject_id: '', chapter: '', title: '', description: '', priority: 'Medium', difficulty: 'Medium', estimated_duration_minutes: 45, target_date: '', progress: 0, confidence: 50 });
  const [examForm, setExamForm] = useState({ title: '', description: '', exam_date: today(), subject_ids: [] });
  const [preview, setPreview] = useState(null);
  const [scheduleForm, setScheduleForm] = useState({ start_date: today(), end_date: today(), max_minutes_per_day: 180, exam_id: '' });
  const [adapted, setAdapted] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [s, t, e, r] = await Promise.all([listSubjects(), listTopics(), listExaminations(), listRevisions()]);
      setSubjects(s); setTopics(t); setExams(e); setRevisions(r);
      setTopicForm((p) => ({ ...p, subject_id: p.subject_id || s[0]?.id || '' }));
    } catch (err) {
      setError(extractApiError(err, 'Failed to load study planning data.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const saveSubject = async (event) => {
    event.preventDefault();
    try {
      await createSubject({ ...subjectForm, name: subjectForm.name.trim(), confidence: Number(subjectForm.confidence) });
      setSubjectForm({ name: '', description: '', difficulty: 'Medium', confidence: 50, priority: 'Medium', color: '#4F46E5' });
      setFeedback('Subject created.');
      await load();
    } catch (err) { setError(extractApiError(err, 'Failed to create subject.')); }
  };

  const saveTopic = async (event) => {
    event.preventDefault();
    if (!topicForm.subject_id) { setError('Select a subject first.'); return; }
    try {
      await createTopic({
        ...topicForm,
        title: topicForm.title.trim(),
        estimated_duration_minutes: Number(topicForm.estimated_duration_minutes),
        target_date: topicForm.target_date || null,
      });
      setTopicForm({ subject_id: subjects[0]?.id || '', chapter: '', title: '', description: '', priority: 'Medium', difficulty: 'Medium', estimated_duration_minutes: 45, target_date: '', progress: 0, confidence: 50 });
      setFeedback('Topic created.');
      await load();
    } catch (err) { setError(extractApiError(err, 'Failed to create topic.')); }
  };

  // Kept as a real handler; no placeholder button behavior.
  const handleSaveExam = async (event) => {
    event.preventDefault();
    try {
      await createExamination({ ...examForm, subject_ids: examForm.subject_ids.filter(Boolean) });
      setExamForm({ title: '', description: '', exam_date: today(), subject_ids: [] });
      setFeedback('Examination created.');
      await load();
    } catch (err) { setError(extractApiError(err, 'Failed to create examination.')); }
  };

  const generatePreview = async (event) => {
    event.preventDefault();
    try {
      setError('');
      const data = await previewStudySchedule({
        start_date: scheduleForm.start_date,
        end_date: scheduleForm.end_date,
        max_minutes_per_day: Number(scheduleForm.max_minutes_per_day),
        exam_id: scheduleForm.exam_id || null,
      });
      setPreview(data);
      setFeedback(data.preview_token ? 'Study schedule preview generated. Nothing was saved.' : 'No incomplete topics available.');
    } catch (err) { setError(extractApiError(err, 'Failed to generate study preview.')); }
  };

  const applyPreview = async () => {
    if (!preview?.preview_token) return;
    try {
      await applyStudySchedule({ preview_token: preview.preview_token, items: [] });
      setPreview(null);
      setFeedback('Preview confirmed and study/revision sessions saved.');
      await load();
    } catch (err) { setError(extractApiError(err, 'Failed to apply preview.')); }
  };

  const handleAdapt = async () => {
    try {
      setAdapted(await adaptMissedStudySessions(today()));
      setFeedback('Missed-session redistribution preview prepared.');
    } catch (err) { setError(extractApiError(err, 'Failed to analyze missed sessions.')); }
  };

  const completeTopic = async (topic) => {
    try {
      await updateTopic(topic.id, { status: 'Completed', progress: 100 });
      setFeedback(`Marked "${topic.title}" completed.`);
      await load();
    } catch (err) { setError(extractApiError(err, 'Failed to update topic.')); }
  };

  const completeRevision = async (revision) => {
    try {
      await updateRevision(revision.id, { status: 'Completed', confidence: revision.confidence, understanding: revision.understanding });
      setFeedback('Revision marked complete.');
      await load();
    } catch (err) { setError(extractApiError(err, 'Failed to update revision.')); }
  };

  if (loading) return <LoadingSpinner label="Loading study planner..." />;

  return (
    <div className="space-y-6">
      {error && <AlertBanner type="error" message={error} onDismiss={() => setError('')} />}
      {feedback && <AlertBanner type="success" message={feedback} onDismiss={() => setFeedback('')} />}

      <div className="flex flex-wrap gap-2 rounded-xl border border-slate-200 bg-white p-2">
        {[
          ['subjects', 'Subjects'], ['topics', 'Topics'], ['exams', 'Examinations'],
          ['preview', 'Schedule Preview'], ['revisions', 'Revision'],
        ].map(([id, label]) => (
          <button key={id} type="button" onClick={() => setTab(id)}
            className={`rounded-lg px-3 py-2 text-sm font-medium ${tab === id ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
            {label}
          </button>
        ))}
      </div>

      {tab === 'subjects' && (
        <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
          <form onSubmit={saveSubject} className="planner-card h-fit space-y-3">
            <h2 className="font-semibold text-slate-900">Add Subject</h2>
            <input className="planner-input" placeholder="Subject name" value={subjectForm.name} onChange={(e) => setSubjectForm({...subjectForm, name: e.target.value})} required />
            <textarea className="planner-input min-h-20" placeholder="Description" value={subjectForm.description} onChange={(e) => setSubjectForm({...subjectForm, description: e.target.value})} />
            <div className="grid grid-cols-2 gap-2">
              <select className="planner-input" value={subjectForm.difficulty} onChange={(e) => setSubjectForm({...subjectForm, difficulty: e.target.value})}>
                {['Easy','Medium','Hard','Very Hard'].map(v => <option key={v}>{v}</option>)}
              </select>
              <select className="planner-input" value={subjectForm.priority} onChange={(e) => setSubjectForm({...subjectForm, priority: e.target.value})}>
                {['Critical','High','Medium','Low'].map(v => <option key={v}>{v}</option>)}
              </select>
            </div>
            <label className="block text-xs font-medium text-slate-600">Confidence: {subjectForm.confidence}%</label>
            <input type="range" min="0" max="100" value={subjectForm.confidence} onChange={(e) => setSubjectForm({...subjectForm, confidence: Number(e.target.value)})} className="w-full" />
            <button className="planner-btn-primary w-full" type="submit"><Plus className="mr-2 h-4 w-4" />Add subject</button>
          </form>
          <div className="space-y-3">
            {subjects.length === 0 ? <EmptyState icon={BookOpen} title="No subjects yet" description="Add a subject to begin tracking your syllabus." /> :
              subjects.map((subject) => (
                <div key={subject.id} className="planner-card flex items-center gap-4">
                  <span className="h-10 w-2 rounded-full" style={{ background: subject.color }} />
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold text-slate-900">{subject.name}</p>
                    <p className="text-sm text-slate-500">{subject.difficulty} difficulty · {subject.priority} priority · {subject.confidence}% confidence</p>
                  </div>
                  <button type="button" className="text-slate-400 hover:text-red-600" aria-label={`Delete ${subject.name}`}
                    onClick={async () => { await deleteSubject(subject.id); await load(); }}>
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
          </div>
        </div>
      )}

      {tab === 'topics' && (
        <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
          <form onSubmit={saveTopic} className="planner-card h-fit space-y-3">
            <h2 className="font-semibold text-slate-900">Add Topic or Subtopic</h2>
            <select className="planner-input" value={topicForm.subject_id} onChange={(e) => setTopicForm({...topicForm, subject_id: e.target.value})} required>
              <option value="">Select subject</option>{subjects.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
            <input className="planner-input" placeholder="Chapter" value={topicForm.chapter} onChange={(e) => setTopicForm({...topicForm, chapter: e.target.value})} />
            <input className="planner-input" placeholder="Topic title" value={topicForm.title} onChange={(e) => setTopicForm({...topicForm, title: e.target.value})} required />
            <textarea className="planner-input min-h-16" placeholder="Description" value={topicForm.description} onChange={(e) => setTopicForm({...topicForm, description: e.target.value})} />
            <div className="grid grid-cols-2 gap-2">
              <select className="planner-input" value={topicForm.priority} onChange={(e) => setTopicForm({...topicForm, priority: e.target.value})}>{['Critical','High','Medium','Low'].map(v => <option key={v}>{v}</option>)}</select>
              <select className="planner-input" value={topicForm.difficulty} onChange={(e) => setTopicForm({...topicForm, difficulty: e.target.value})}>{['Easy','Medium','Hard','Very Hard'].map(v => <option key={v}>{v}</option>)}</select>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <input className="planner-input" type="number" min="5" max="1440" value={topicForm.estimated_duration_minutes} onChange={(e) => setTopicForm({...topicForm, estimated_duration_minutes: e.target.value})} />
              <input className="planner-input" type="date" value={topicForm.target_date} onChange={(e) => setTopicForm({...topicForm, target_date: e.target.value})} />
            </div>
            <button className="planner-btn-primary w-full" type="submit"><Plus className="mr-2 h-4 w-4" />Add topic</button>
          </form>
          <div className="space-y-2">
            {topics.length === 0 ? <EmptyState icon={BookOpen} title="No topics yet" description="Create chapters and topics under your subjects." /> :
              topics.map(topic => (
                <div key={topic.id} className="planner-card">
                  <div className="flex items-start gap-3">
                    <button type="button" onClick={() => completeTopic(topic)} className={topic.status === 'Completed' ? 'text-emerald-600' : 'text-slate-300 hover:text-emerald-600'} aria-label={`Complete ${topic.title}`}>
                      <CheckCircle2 className="h-5 w-5" />
                    </button>
                    <div className="flex-1">
                      <p className="font-medium text-slate-900">{topic.title}</p>
                      <p className="text-xs text-slate-500">{topic.chapter || 'No chapter'} · {topic.difficulty} · {topic.priority} · {topic.progress}%</p>
                    </div>
                    <button type="button" className="text-slate-400 hover:text-red-600" onClick={async () => { await deleteTopic(topic.id); await load(); }}><Trash2 className="h-4 w-4" /></button>
                  </div>
                </div>
              ))}
          </div>
        </div>
      )}

      {tab === 'exams' && (
        <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
          <form onSubmit={handleSaveExam} className="planner-card h-fit space-y-3">
            <h2 className="font-semibold text-slate-900">Add Examination</h2>
            <input className="planner-input" placeholder="Examination title" value={examForm.title} onChange={(e) => setExamForm({...examForm, title: e.target.value})} required />
            <input className="planner-input" type="date" value={examForm.exam_date} onChange={(e) => setExamForm({...examForm, exam_date: e.target.value})} required />
            <textarea className="planner-input min-h-16" placeholder="Description" value={examForm.description} onChange={(e) => setExamForm({...examForm, description: e.target.value})} />
            <select className="planner-input" multiple value={examForm.subject_ids} onChange={(e) => setExamForm({...examForm, subject_ids: Array.from(e.target.selectedOptions, o => o.value)})}>
              {subjects.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
            <button className="planner-btn-primary w-full" type="submit"><CalendarDays className="mr-2 h-4 w-4" />Add examination</button>
          </form>
          <div className="space-y-2">
            {exams.length === 0 ? <EmptyState icon={CalendarDays} title="No examinations" description="Add exam dates to prioritize remaining syllabus." /> :
              exams.map(exam => <div key={exam.id} className="planner-card flex items-center">
                <div className="flex-1"><p className="font-semibold">{exam.title}</p><p className="text-sm text-slate-500">{exam.exam_date} · {exam.subject_ids.length} subject(s)</p></div>
                <button type="button" className="text-slate-400 hover:text-red-600" onClick={async () => { await deleteExamination(exam.id); await load(); }}><Trash2 className="h-4 w-4" /></button>
              </div>)}
          </div>
        </div>
      )}

      {tab === 'preview' && (
        <div className="space-y-4">
          <form onSubmit={generatePreview} className="planner-card grid gap-3 md:grid-cols-4">
            <input className="planner-input" type="date" value={scheduleForm.start_date} onChange={(e) => setScheduleForm({...scheduleForm, start_date: e.target.value})} required />
            <input className="planner-input" type="date" value={scheduleForm.end_date} onChange={(e) => setScheduleForm({...scheduleForm, end_date: e.target.value})} required />
            <input className="planner-input" type="number" min="30" max="720" value={scheduleForm.max_minutes_per_day} onChange={(e) => setScheduleForm({...scheduleForm, max_minutes_per_day: e.target.value})} />
            <select className="planner-input" value={scheduleForm.exam_id} onChange={(e) => setScheduleForm({...scheduleForm, exam_id: e.target.value})}><option value="">All subjects</option>{exams.map(e => <option key={e.id} value={e.id}>{e.title}</option>)}</select>
            <button className="planner-btn-primary md:col-span-4" type="submit"><RefreshCw className="mr-2 h-4 w-4" />Generate preview</button>
          </form>
          {preview ? (
            <div className="planner-card">
              <div className="mb-4 flex items-center justify-between">
                <div><p className="font-semibold text-slate-900">Preview only</p><p className="text-sm text-slate-500">{preview.summary?.scheduled_items || 0} study items · {preview.summary?.revision_sessions || 0} revision suggestions</p></div>
                {preview.preview_token && <button type="button" className="planner-btn-primary" onClick={applyPreview}>Confirm and save sessions</button>}
              </div>
              {preview.days?.length ? preview.days.map(day => (
                <div key={day.date} className="mb-3 rounded-lg border border-slate-200 p-3">
                  <p className="mb-2 text-sm font-semibold">{day.date}</p>
                  {day.items?.length ? day.items.map((item, i) => <p key={i} className="text-sm text-slate-600">• {item.title} · {item.start_utc?.slice(11,16)}–{item.end_utc?.slice(11,16)}</p>) : <p className="text-sm text-slate-400">No available study slot</p>}
                </div>
              )) : <EmptyState icon={Clock3} title="No preview items" description="Add incomplete topics or broaden the date range." />}
            </div>
          ) : <EmptyState icon={RefreshCw} title="Generate a study preview" description="Sessions respect routines and existing availability and are never saved automatically." />}
          <div className="flex items-center gap-3">
            <button type="button" className="planner-btn-secondary" onClick={handleAdapt}>Preview missed-session redistribution</button>
            {adapted && <span className="text-sm text-slate-600">{adapted.missed_count} missed session(s) identified</span>}
          </div>
        </div>
      )}

      {tab === 'revisions' && (
        <div className="space-y-3">
          {revisions.length === 0 ? <EmptyState icon={RefreshCw} title="No revision sessions" description="Generate a study preview to receive revision recommendations." /> :
            revisions.map(r => (
              <div key={r.id} className="planner-card flex items-center gap-3">
                <div className="flex-1"><p className="font-medium text-slate-900">Revision · {r.scheduled_date}</p><p className="text-sm text-slate-500">Every {r.interval_days} day(s) · confidence {r.confidence}% · understanding {r.understanding}% · {r.status}</p></div>
                {r.status !== 'Completed' && <button type="button" className="planner-btn-secondary" onClick={() => completeRevision(r)}>Mark complete</button>}
              </div>
            ))}
        </div>
      )}
    </div>
  );
}
