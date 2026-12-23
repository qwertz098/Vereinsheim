// What the members' area gets from the server (backend/app/memberarea/pages.py).
export interface PersonRef { id: number; first_name: string; last_name: string; me: boolean }
export interface MyDate {
  id: number;
  title: string;
  start_date: string;
  start_time: string | null;
  end_date: string | null;
  end_time: string | null;
  place: string;
  map_url: string;
  html: string;
  department_name: string;
  contact: { name: string; email: string; phone: string } | null;
  contact_text: string;
  attachments: { id: number; name: string }[];
  members_only: boolean;
}
export interface Start {
  first_name: string;
  people: PersonRef[];
  parts: Record<string, number[]>;
  dates: boolean;
  next_dates: MyDate[];
  password: boolean;
  can_login: boolean;
}
export interface Options { login: boolean; mail: boolean; demo: boolean }
export interface Profile {
  id: number;
  first_name: string;
  last_name: string;
  member_no: string | null;
  birth_date: string | null;
  street: string;
  postcode: string;
  city: string;
  country: string;
  phone: string;
  email: string;
  joined_on: string;
  left_on: string | null;
  departments: { name: string; since: string }[];
  groups: { name: string; role: string }[];
  contacts: { kind: string; name: string; relation: string; phone: string; email: string }[];
  contact_email: string;
  proof: boolean;
}
export interface Access {
  login: string;
  password: boolean;
  can_login: boolean;
  needs_old: boolean;
  mail: boolean;
  via: "link" | "password" | "mail";
  link_until: string | null;
  others: number;
  min_password: number;
}
