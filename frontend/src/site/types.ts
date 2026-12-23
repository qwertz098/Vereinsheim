// Shapes of the website's public answers (backend app/homepage/public.py) and of the editors' answers (admin.py).

export interface PublicPhoto {
  id: number;
  url: string;
  thumb_url: string;
  width: number;
  height: number;
  caption: string;
  alt: string;
}
export interface DepartmentLink {
  path: string; // "" when the department has no published page
  name: string;
}
export interface PublicEvent {
  id: number;
  path: string | null;
  short: string; // the permanent short link /p/<code>
  title: string;
  start_date: string;
  start_time: string | null;
  end_date: string | null;
  end_time: string | null;
  all_day: boolean;
  place: string;
  map_url: string;
  html: string;
  department: DepartmentLink | null;
  contact: { name: string; email: string; phone: string } | null;
  contact_text: string;
  attachments: { id: number; name: string; url: string }[];
  ics_url: string;
}
export interface PostCard {
  path: string;
  title: string;
  summary: string;
  post_date: string;
  department: DepartmentLink | null;
  cover: PublicPhoto | null;
}
export interface PageLink {
  kind: string;
  path: string;
  title: string;
}
export interface PublicPost extends PostCard {
  short: string;
  page: PageLink | null;
  html: string;
  photos: PublicPhoto[];
  event: PublicEvent | null;
}
export interface PostsPage {
  items: PostCard[];
  total: number;
}
export interface MenuItem extends PageLink {
  children: PageLink[];
}
export interface PublicPage {
  kind: string; // page | department | calendar | blog | home
  path: string;
  short: string;
  title: string;
  summary: string;
  html: string;
  photo: PublicPhoto | null;
  parent: PageLink | null;
  children: PageLink[];
  events: PublicEvent[];
  blog: PostsPage | null;
}
export interface Site {
  layout: "classic" | "magazine" | "compact";
  heading_font: string;
  body_font: string;
  css_url: string;
  description: string;
  menu: MenuItem[];
  footer: PageLink[];
  calendar_path: string | null;
  blog_path: string | null;
}
export interface Home {
  title: string;
  text: string;
  hero: PublicPhoto | null;
  page: PublicPage | null;
  departments: { path: string; title: string; summary: string; photo: PublicPhoto | null }[];
  events: PublicEvent[];
  posts: PostCard[];
}
export interface Resolved {
  kind: "home" | "page" | "post" | "event" | "redirect";
  to: string;
  home: Home | null;
  page: PublicPage | null;
  post: PublicPost | null;
  event: PublicEvent | null;
}

/** The address of a page, post or date on the website (paths come without the leading slash). */
export function href(path: string | null | undefined): string {
  return `/${path ?? ""}`;
}

// --- the editors' side -----------------------------------------------------------------------------------------------

export type Status = "draft" | "review" | "published";

export interface Tag {
  id: number;
  member_id: number | null;
  name: string;
  group_id: number | null;
  source: string;
  confirmed: boolean;
}
export interface Photo {
  id: number;
  post_id: number | null;
  event_id: number | null;
  width: number;
  height: number;
  caption: string;
  alt: string;
  no_people: boolean;
  sort: number;
  thumb_url: string;
  large_url: string;
  allowed: boolean; // everybody on it agreed (or nobody is on it)
  used: boolean; // published content shows it
  public: boolean; // both
  members: boolean; // allowed, and shown with a date only for members
  untagged: boolean;
  blockers: { member_id: number | null; name: string; state: string }[];
  tags: Tag[];
  uploaded_by: string;
  created_at: string;
}
export interface EventItem {
  id: number;
  slug: string;
  code: string;
  path: string | null;
  title: string;
  start_date: string;
  start_time: string | null;
  end_date: string | null;
  end_time: string | null;
  all_day: boolean;
  place: string;
  body: string;
  department_id: number | null;
  department_name: string;
  members_only: boolean;
  contact_member_id: number | null;
  contact_name: string;
  contact_public: boolean;
  contact_text: string;
  attachments: EventAttachment[];
  status: Status;
  author_name: string;
  mine: boolean;
  review_note: string;
  updated_at: string;
  published_at: string | null;
}
export interface EventDetail extends EventItem {
  photos: Photo[];
}
export interface EventAttachment {
  id: number;
  name: string;
  media_type: string;
  size: number;
}
export interface PostItem {
  id: number;
  slug: string;
  code: string;
  path: string | null;
  page_id: number | null;
  title: string;
  summary: string;
  body: string;
  post_date: string;
  department_id: number | null;
  department_name: string;
  event_id: number | null;
  cover_photo_id: number | null;
  status: Status;
  author_name: string;
  mine: boolean;
  review_note: string;
  photo_count: number;
  page_ids: number[];
  created_at: string;
  updated_at: string;
  published_at: string | null;
}
export interface PostDetail extends PostItem {
  photos: Photo[];
}
export interface Person {
  id: number;
  first_name: string;
  last_name: string;
  member_no: string | null;
  city: string;
  groups: string;
  consent: "yes" | "no" | "missing";
}
export interface People {
  items: Person[];
}
export interface GroupChoice {
  id: number;
  title: string;
}
export interface PhotoChange {
  caption?: string;
  alt?: string;
  no_people?: boolean;
  member_ids?: number[];
  group_ids?: number[];
  drop_unknown?: boolean;
}
