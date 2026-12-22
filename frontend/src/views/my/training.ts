// The trainings of a person in the members' area (backend/app/attendance/member.py, training/member.py).
import { api } from "../../api";

export interface MySession {
  key: string;
  group_id: number;
  group_name: string;
  schedule_id: number | null;
  session_id: number | null;
  day: string;
  start_time: string;
  end_time: string;
  place: string;
  cancelled: boolean;
  break_label: string;
  absent: boolean;
  may_tell: boolean;
  status: "present" | "excused" | "absent" | null;
  plan_id: number | null;
}
export interface MyTraining {
  member_id: number;
  can_tell: boolean;
  coming: MySession[];
  past: MySession[];
  counts: { year: number; group_id: number; group_name: string; present: number; excused: number; absent: number }[];
}
export interface MyPlan {
  id: number;
  minutes: number;
  parts: { phase: string; title: string; minutes: number; exercise_id: number | null; description_html: string; equipment: string; links: string[]; picture_version: number }[];
}

export const loadTraining = (member: number) => api.get<MyTraining>(`/public/my/attendance/${member}`);

/** Say that somebody will not come to a training, or that they will after all. */
export const tellAbsence = (member: number, s: MySession, absent: boolean) =>
  api.post<MyTraining>(`/public/my/attendance/${member}/absence`, {
    group_id: s.group_id, day: s.day, absent, ...(s.schedule_id !== null ? { schedule_id: s.schedule_id } : { session_id: s.session_id }),
  });

/** The next trainings worth showing on the start page: up to and with the first that takes place. */
export function nextOf(coming: MySession[]): MySession[] {
  const first = coming.findIndex((s) => !s.cancelled);
  return first < 0 ? coming.slice(0, 1) : coming.slice(0, first + 1).slice(-3);
}
