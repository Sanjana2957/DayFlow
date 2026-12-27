export const PERSONA_OPTIONS = [
  { value: 'student', label: 'Student' },
  { value: 'working_professional', label: 'Working Professional' },
  { value: 'freelancer', label: 'Freelancer' },
  { value: 'entrepreneur', label: 'Entrepreneur / Business Owner' },
  { value: 'self_employed', label: 'Self-employed' },
  { value: 'other', label: 'Other' },
];

export function isStudentPersona(user) {
  return user?.persona === 'student';
}
