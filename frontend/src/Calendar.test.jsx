import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Calendar from './pages/Calendar';

const calendarMocks = vi.hoisted(() => ({
  persona: 'student',
  fetchCalendarEvents: vi.fn(),
}));

vi.mock('./context/AuthContext', () => ({
  useAuth: () => ({ user: { persona: calendarMocks.persona } }),
}));

vi.mock('./services/calendarService', () => ({
  fetchCalendarEvents: calendarMocks.fetchCalendarEvents,
}));

vi.mock('@fullcalendar/react', async () => {
  const React = await import('react');
  return {
    default: ({ events, datesSet, eventClick }) => {
      React.useEffect(() => {
        datesSet({
          startStr: '2027-01-01T00:00:00Z',
          endStr: '2027-02-01T00:00:00Z',
        });
      }, [datesSet]);

      return React.createElement(
        'div',
        { 'data-testid': 'calendar-events' },
        events.map((event) => React.createElement(
          'button',
          {
            key: event.id,
            type: 'button',
            onClick: () => eventClick({
              event: {
                title: event.title,
                start: new Date(event.start),
                end: event.end ? new Date(event.end) : null,
                allDay: event.allDay,
                extendedProps: event.extendedProps,
              },
            }),
          },
          event.title,
        )),
      );
    },
  };
});

const API_EVENTS = [
  { id: 'task-1', title: 'Project task', start: '2027-01-05T09:00:00Z', extendedProps: { eventType: 'task' } },
  { id: 'deadline-1', title: 'Due: Project task', start: '2027-01-06', allDay: true, extendedProps: { eventType: 'deadline' } },
  { id: 'exam-1', title: 'Exam: Biology final', start: '2027-01-10', allDay: true, extendedProps: { eventType: 'exam', examId: 'exam-1' } },
  { id: 'routine-1', title: 'Morning routine', start: '2027-01-05T07:00:00Z', extendedProps: { eventType: 'routine' } },
  { id: 'goal-1', title: 'Read more', start: '2027-01-20', extendedProps: { eventType: 'goal' } },
  { id: 'milestone-1', title: 'Read five books', start: '2027-01-15', extendedProps: { eventType: 'milestone' } },
  { id: 'topic-1', title: 'Cell structure', start: '2027-01-07', extendedProps: { eventType: 'topic' } },
];

function renderCalendar() {
  return render(
    <MemoryRouter>
      <Calendar />
    </MemoryRouter>,
  );
}

describe('Calendar profession-based event visibility', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    calendarMocks.persona = 'student';
    calendarMocks.fetchCalendarEvents.mockResolvedValue({ events: API_EVENTS });
  });

  it('shows tasks and exams to students, excludes non-task records, and links exams to Study Planner', async () => {
    renderCalendar();

    expect(await screen.findByRole('button', { name: 'Project task' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Due: Project task' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Exam: Biology final' })).toBeInTheDocument();
    expect(screen.queryByText('Morning routine')).not.toBeInTheDocument();
    expect(screen.queryByText('Read more')).not.toBeInTheDocument();
    expect(screen.queryByText('Read five books')).not.toBeInTheDocument();
    expect(screen.queryByText('Cell structure')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Exam: Biology final' }));
    expect(await screen.findByRole('link', { name: 'Open Study Planner' })).toHaveAttribute(
      'href',
      '/study-planner',
    );
  });

  it('shows only tasks to non-students', async () => {
    calendarMocks.persona = 'freelancer';
    renderCalendar();

    expect(await screen.findByRole('button', { name: 'Project task' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Due: Project task' })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByText('Exam: Biology final')).not.toBeInTheDocument();
    });
    expect(screen.queryByText('Morning routine')).not.toBeInTheDocument();
    expect(screen.queryByText('Read more')).not.toBeInTheDocument();
    expect(screen.queryByText('Read five books')).not.toBeInTheDocument();
    expect(screen.queryByText('Cell structure')).not.toBeInTheDocument();
  });

  it('refetches and immediately hides exams when profession changes', async () => {
    const view = renderCalendar();
    expect(await screen.findByRole('button', { name: 'Exam: Biology final' })).toBeInTheDocument();
    const initialFetchCount = calendarMocks.fetchCalendarEvents.mock.calls.length;

    calendarMocks.persona = 'other';
    view.rerender(
      <MemoryRouter>
        <Calendar />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.queryByText('Exam: Biology final')).not.toBeInTheDocument();
      expect(calendarMocks.fetchCalendarEvents.mock.calls.length).toBeGreaterThan(initialFetchCount);
    });
    expect(screen.getByRole('button', { name: 'Project task' })).toBeInTheDocument();
  });
});
