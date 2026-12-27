import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import FullCalendar from '@fullcalendar/react';
import dayGridPlugin from '@fullcalendar/daygrid';
import timeGridPlugin from '@fullcalendar/timegrid';
import interactionPlugin from '@fullcalendar/interaction';
import AlertBanner from '../components/common/AlertBanner';
import { PriorityBadge, StatusBadge } from '../components/common/Badges';
import Modal from '../components/common/Modal';
import { useAuth } from '../context/AuthContext';
import { extractApiError } from '../services/api';
import { fetchCalendarEvents } from '../services/calendarService';

function styleCalendarEvent(event) {
  const type = event.extendedProps?.eventType;
  const status = event.extendedProps?.status;
  if (status === 'Completed') {
    return {
      ...event,
      backgroundColor: '#10b9b0',
      borderColor: '#10b9b0',
      textColor: '#ffffff',
    };
  }
  if (type === 'exam') {
    return {
      ...event,
      backgroundColor: '#c52a9b',
      borderColor: '#c52a9b',
      textColor: '#ffffff',
    };
  }
  if (type === 'deadline') {
    return {
      ...event,
      backgroundColor: '#7955e8',
      borderColor: '#7955e8',
      textColor: '#ffffff',
    };
  }
  return {
    ...event,
    backgroundColor: '#399bff',
    borderColor: '#399bff',
    textColor: '#ffffff',
  };
}

export default function Calendar() {
  const { user } = useAuth();
  const isStudent = user?.persona === 'student';
  const [events, setEvents] = useState([]);
  const [error, setError] = useState('');
  const [selectedEvent, setSelectedEvent] = useState(null);
  const [loading, setLoading] = useState(false);
  const [dateRange, setDateRange] = useState(null);

  const handleDatesSet = useCallback((dateInfo) => {
    setDateRange({
      start: dateInfo.startStr.slice(0, 10),
      end: dateInfo.endStr.slice(0, 10),
    });
  }, []);

  useEffect(() => {
    if (!dateRange) return undefined;
    let active = true;
    setLoading(true);
    setError('');
    fetchCalendarEvents(dateRange)
      .then((data) => {
        if (active) setEvents(data.events || []);
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, 'Unable to load calendar events.'));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [dateRange, user?.persona]);

  useEffect(() => {
    if (!isStudent && selectedEvent?.eventType === 'exam') {
      setSelectedEvent(null);
    }
  }, [isStudent, selectedEvent]);

  const handleEventClick = useCallback((info) => {
    setSelectedEvent({
      title: info.event.title,
      start: info.event.start,
      end: info.event.end,
      allDay: info.event.allDay,
      ...info.event.extendedProps,
    });
  }, []);

  const visibleEvents = events
    .filter((event) => {
      const type = event.extendedProps?.eventType;
      return type === 'task' || type === 'deadline' || (isStudent && type === 'exam');
    })
    .map(styleCalendarEvent);

  return (
    <div className="space-y-5">
      <div className="planner-card flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="dashboard-eyebrow">SCHEDULE OVERVIEW</p>
          <h2 className="mt-1 text-xl font-bold tracking-tight text-slate-900">Calendar & Schedule</h2>
          <p className="mt-0.5 text-sm text-slate-500">
            {isStudent
              ? 'Color-coded view of your tasks, deadlines, and examination dates.'
              : 'Color-coded view of your tasks and deadlines.'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="mr-2 hidden md:flex items-center gap-3 text-xs text-slate-500">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#399bff]" /> Tasks
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#7955e8]" /> Deadlines
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#10b9b0]" /> Completed
            </span>
            {isStudent && (
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-[#c52a9b]" /> Exams
              </span>
            )}
          </div>
          <Link to="/tasks" className="planner-btn-secondary">
            Manage Tasks
          </Link>
          <Link to="/goals" className="planner-btn-secondary">
            Manage Routines
          </Link>
        </div>
      </div>

      <AlertBanner variant="error" message={error} />
      {loading && <p className="text-xs text-slate-500" role="status">Loading calendar events...</p>}

      <div className="planner-card planner-calendar p-4 sm:p-6 overflow-x-auto">
        <div className="min-w-[600px] sm:min-w-0">
          <FullCalendar
            plugins={[dayGridPlugin, timeGridPlugin, interactionPlugin]}
            initialView="dayGridMonth"
            headerToolbar={{
              left: 'prev,next today',
              center: 'title',
              right: 'dayGridMonth,timeGridWeek,timeGridDay',
            }}
            events={visibleEvents}
            datesSet={handleDatesSet}
            eventClick={handleEventClick}
            height="auto"
            nowIndicator
            dayMaxEvents={3}
          />
        </div>
      </div>

      {/* Event Detail Popup */}
      <Modal
        isOpen={Boolean(selectedEvent)}
        onClose={() => setSelectedEvent(null)}
        title={selectedEvent?.title || 'Event Details'}
        maxWidth="max-w-md"
      >
        {selectedEvent && (
          <div className="space-y-3 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              {selectedEvent.category && (
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                  {selectedEvent.category}
                </span>
              )}
              {selectedEvent.priority && <PriorityBadge priority={selectedEvent.priority} />}
              {selectedEvent.status && <StatusBadge status={selectedEvent.status} />}
            </div>

            {selectedEvent.description && (
              <p className="text-slate-600">{selectedEvent.description}</p>
            )}

            <div className="rounded-xl bg-slate-50 p-3.5 text-xs text-slate-600 space-y-1">
              <p>
                <strong>Type:</strong> {selectedEvent.eventType}
              </p>
              {selectedEvent.start && (
                <p>
                  <strong>When:</strong>{' '}
                  {selectedEvent.allDay
                    ? selectedEvent.start.toLocaleDateString()
                    : selectedEvent.start.toLocaleString()}
                </p>
              )}
              {selectedEvent.durationMinutes && (
                <p>
                  <strong>Duration:</strong> {selectedEvent.durationMinutes} min
                </p>
              )}
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setSelectedEvent(null)}
                className="planner-btn-secondary"
              >
                Close
              </button>
              <Link
                to={selectedEvent.eventType === 'exam' ? '/study-planner' : '/tasks'}
                className="planner-btn-primary"
                onClick={() => setSelectedEvent(null)}
              >
                {selectedEvent.eventType === 'exam' ? 'Open Study Planner' : 'Open Tasks'}
              </Link>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
