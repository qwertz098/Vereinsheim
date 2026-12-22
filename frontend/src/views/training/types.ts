// Answers of the training plan's commands (backend/app/training/).
export const CATEGORIES = ["warmup", "technique", "tactics", "fitness", "coordination", "game", "cooldown"];
export const PHASES = ["warmup", "main", "cooldown"];
export const INTENSITIES = ["low", "medium", "high"] as const;

/** An exercise in a list; the one that is opened has the rest (`Exercise`). */
export interface ExerciseRow {
  id: number;
  title: string;
  category: string;
  tags: string[];
  minutes: number | null;
  intensity: string;
  department_name: string;
  active: boolean;
}

export interface Exercise extends ExerciseRow {
  description: string;
  description_html: string;
  equipment: string;
  min_age: number | null;
  max_age: number | null;
  links: string[];
  department_id: number | null;
  discipline_id: number | null;
  discipline_name: string;
  picture: boolean;
  picture_version: number;
  used: number;
  picture_data?: string;
}

export interface Item {
  id: number;
  phase: string;
  exercise_id: number | null;
  title: string;
  minutes: number;
  done_minutes: number | null;
  note: string;
  category: string;
  intensity: string;
  exercise_active: boolean;
}

/** An item as the editors send it. */
export interface ItemInput {
  id?: number | null;
  phase: string;
  exercise_id: number | null;
  title: string;
  minutes: number;
  note: string;
}

export interface Cycle {
  id: number;
  group_id: number;
  parent_id: number | null;
  kind: "macro" | "meso";
  name: string;
  first_day: string;
  last_day: string;
  goals: string;
}

export interface Answers {
  count: number;
  needed: number;
  shown: boolean;
  average: number | null;
  comments: string[];
}

export interface Plan {
  id: number | null;
  group_id: number;
  group_name: string;
  day: string;
  schedule_id: number | null;
  session_id: number | null;
  start_time: string;
  end_time: string;
  place: string;
  session_minutes: number;
  cancelled: boolean;
  linked: boolean;
  note: string;
  coach_member_id: number | null;
  coach_name: string;
  leaders: { member_id: number; name: string }[];
  items: Item[];
  minutes: number;
  reported: boolean;
  rating: number | null;
  feedback_note: string;
  feedback_worked: string;
  feedback_at: string | null;
  feedback_link: { open: boolean; until: string | null } | null;
  answers: Answers | null;
  cycles: Cycle[];
  slot_template_id: number | null;
  shared: boolean; // the participants see its parts in the members' area
  can_share: boolean; // the members' area has a page for it
}

export interface SessionRow {
  key: string;
  group_id: number;
  group_name: string;
  day: string;
  start_time: string;
  end_time: string;
  place: string;
  cancelled: boolean;
  schedule_id: number | null;
  session_id: number | null;
  session_minutes: number;
  plan: { id: number; items: number; minutes: number; reported: boolean; rating: number | null; coach_name: string } | null;
  slot_template_id: number | null;
}

export interface TemplateChoice {
  id: number;
  name: string;
  minutes: number;
}

export interface Template extends TemplateChoice {
  note: string;
  schedule_id: number | null;
  items: Item[];
}

export interface Slot {
  schedule_id: number;
  group_id: number;
  group_name: string;
  weekday: number;
  start_time: string;
  end_time: string;
}

export interface Settings {
  categories: string[];
  phases: string[];
  coach_access: boolean;
  coach_days_back: number;
  coach_days_ahead: number;
  participant_feedback: boolean;
  feedback_who: "participants" | "parents" | "both";
  feedback_min_age: number;
  feedback_days: number;
  min_answers: number;
}

export interface FeedbackInput {
  rating: number | null;
  note: string;
  worked: string;
  done: { item_id: number; done_minutes: number | null }[];
  clear?: boolean;
}

export interface MinutesRow {
  key: string;
  planned: number;
  done: number;
}

export interface Statistics {
  first: string;
  last: string;
  plans: number;
  not_held: number;
  reported: number;
  planned: number;
  planned_reported: number;
  done: number;
  attendance: boolean;
  categories: MinutesRow[];
  tags: MinutesRow[];
  phases: MinutesRow[];
  months: { month: string; plans: number; reported: number; planned: number; done: number; rating: number | null; ratings: number; participants: number | null; answers: number }[];
  groups: { group_id: number; name: string; plans: number; sessions: number; with_plan: number; present_with_plan: number | null; present_without_plan: number | null; correlation: number | null; pairs: number }[];
  coaches: { member_id: number | null; name: string; plans: number; reported: number; planned: number; done: number; rating: number | null }[];
}

/** What the plan editor needs of its page: the administration's API or the coach's link. */
export interface PlanApi {
  searchExercises(q: string): Promise<ExerciseRow[]>;
  exercise(id: number): Promise<Exercise>;
  save(plan: Plan, items: ItemInput[], note: string, coachMemberId?: number | null): Promise<Plan>;
  copy(plan: Plan, source: "last_week" | "template", templateId: number | null, replace: boolean): Promise<Plan>;
  feedback(plan: Plan, input: FeedbackInput): Promise<Plan>;
  link(plan: Plan, close: boolean): Promise<{ path: string; plan: Plan }>;
  share(plan: Plan, shared: boolean): Promise<Plan>;
}
