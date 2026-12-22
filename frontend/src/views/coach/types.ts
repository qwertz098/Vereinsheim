// Answers of the coach link's commands (backend/app/coachlinks.py, app/attendance/coach.py).
export interface CoachAuth {
  token: string;
  pin: string;
}

export interface GroupRef {
  id: number;
  name: string;
  role: string;
}

export interface CoachStart {
  first_name: string;
  expires_at: string | null;
  today: string;
  attendance: boolean;
  messages: boolean;
  message_groups: number[];
  message_duty: boolean;
  website: boolean;
  competitions: boolean;
  training: boolean;
  facilities: boolean;
  groups: GroupRef[];
  back_days: number;
  own_sessions: boolean;
  payments: boolean;
  workhours: boolean;
  qualifications: boolean;
  badges: boolean;
}

export interface SessionOut {
  key: string;
  session_id: number | null;
  schedule_id: number | null;
  group_id: number;
  day: string;
  start_time: string;
  end_time: string;
  place: string;
  note: string;
  cancelled: boolean;
  break_label: string;
  board_cancelled: boolean;
  added_by_coach: boolean;
  recorded: number;
  present: number;
}

export interface CoachSession extends SessionOut {
  group_name: string;
  editable: boolean;
  told: number; // said ahead that they will not come
}

export type Status = "present" | "excused" | "absent";

export interface PersonRow {
  member_id: number | null;
  name: string;
  role: string;
  status: Status | null;
  in_group: boolean;
  resting: boolean; // the membership rests that day: not expected
  told: boolean; // said ahead that they will not come
}

export interface SessionDetail {
  session: SessionOut;
  group_name: string;
  people: PersonRow[];
  editable?: boolean;
  consents_missing?: number[]; // the coach's page only: who has a consent text to answer
}

export interface MonthHours {
  month: string;
  sessions: number;
  minutes: number;
}

export interface Hours {
  months: MonthHours[];
  sessions: number;
  minutes: number;
}

export interface MemberCount {
  member_id: number | null;
  name: string;
  role: string;
  present: number;
  excused: number;
  absent: number;
  rate: number;
}

export interface GroupCount {
  group_id: number;
  name: string;
  held: number;
  cancelled: number;
  average_present: number;
  members: MemberCount[];
}

/** 90 → "1:30" (hours and minutes). */
export function hoursText(minutes: number): string {
  return `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`;
}
