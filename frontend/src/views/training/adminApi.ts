// The plan editor's API in the administration (right "training").
import { api } from "../../api";
import type { Exercise, ExerciseRow, FeedbackInput, ItemInput, Plan, PlanApi } from "./types";

export const PICKED = 12; // exercises a search in the plan shows

const where = (p: Plan) => ({ group_id: p.group_id, day: p.day, schedule_id: p.schedule_id, session_id: p.session_id });

export const adminPlanApi: PlanApi = {
  searchExercises: async (q: string) => (await api.get<{ items: ExerciseRow[] }>("/training/exercises", { q, limit: PICKED })).items,
  exercise: (id: number) => api.get<Exercise>(`/training/exercises/${id}`),
  save: (p: Plan, items: ItemInput[], note: string, coachMemberId?: number | null) =>
    api.post<Plan>("/training/plans", {
      ...where(p), id: p.id ?? undefined, note, items, coach_member_id: coachMemberId,
      ...(p.linked ? {} : { start_time: p.start_time, end_time: p.end_time }),
    }),
  copy: (p: Plan, source, templateId, replace) =>
    api.post<Plan>("/training/plans/copy", {
      ...where(p), source, template_id: templateId ?? undefined, replace, target_id: p.id ?? undefined,
      ...(p.linked ? {} : { start_time: p.start_time, end_time: p.end_time }),
    }),
  feedback: (p: Plan, input: FeedbackInput) => api.post<Plan>(`/training/plans/${p.id}/feedback`, input),
  share: (p: Plan, shared: boolean) => api.put<Plan>(`/training/plans/${p.id}/shared`, { shared }),
  link: async (p: Plan, close: boolean) =>
    close ? { path: "", plan: await api.del<Plan>(`/training/plans/${p.id}/feedback-link`) } : api.post<{ path: string; plan: Plan }>(`/training/plans/${p.id}/feedback-link`, {}),
};

export const pictureUrl = (e: Exercise) => `/api/v1/training/exercises/${e.id}/picture?v=${e.picture_version}`;
