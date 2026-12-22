import { describe, expect, it, vi } from "vitest";

vi.mock("../../theme", () => ({ look: { minor_units: 2, currency: "EUR", timezone: "Europe/Berlin" } }));

import { bookingBody, bookingDays, bookingForm, conflictCount, facilityBody, facilityForm, itemBody, itemForm, readAmount, requestBody } from "./forms";
import type { Booking, Facility, Item, Slot } from "./types";

// what the server's inputs accept (backend app/facilities: BookingIn, ItemIn, FacilityIn, RequestIn); anything else is
// refused as an unknown field, so a row edited in the page must come back with these only
const BOOKING_IN = ["id", "facility_id", "title", "kind", "group_id", "renter", "contact", "first_day", "last_day", "start_time", "end_time", "repeat", "skip_closed", "note"];
const ITEM_IN = ["id", "name", "category", "number", "facility_id", "location", "department_id", "value", "purchase_date", "condition", "stock", "quantity", "note"];
const FACILITY_IN = ["id", "parent_id", "name", "kind", "owner", "capacity", "address", "covers", "hours", "holiday_closed", "public", "note", "sort", "active"];

const booking: Booking = {
  id: 7, facility_id: 1, facility_name: "Hall", title: "Match", kind: "match", group_id: null, group_name: "", renter: "", contact: "", first_day: "2027-01-05",
  last_day: "2027-01-05", start_time: "18:00", end_time: "20:00", repeat: "none", skip_closed: true, status: "approved", requested_by: "", decided_at: null, reason: "",
  note: "", skipped: [],
};
const facility: Facility = {
  id: 3, parent_id: null, name: "Hall", full_name: "Hall", kind: "hall", owner: "own", capacity: 100, address: "", covers: [], holiday_closed: false, public: true,
  hours: { "0": [["08:00", "12:00"], ["14:00", "24:00"]], "1": [] }, note: "", sort: 2, active: true, feed: true,
};
const item: Item = {
  id: 4, name: "Pump", category: "", number: "", facility_id: null, facility_name: "", location: "", department_id: null, department_name: "", value: 100, purchase_date: null,
  condition: "good", stock: false, quantity: 1, lent: 0, available: 1, overdue: 0, note: "",
};

const t = (key: string, args: string[]) => `${key} ${args.join(" ")}`;
const day = (d: string) => d;
const slot = (key: string, conflict_with: string[], occupies = true) => ({ key, conflict_with, occupies }) as Slot;

describe("what the forms of the halls send", () => {
  it("sends only the fields the server knows when a row is edited", () => {
    expect(Object.keys(bookingBody(bookingForm(booking))).toSorted()).toEqual(BOOKING_IN.toSorted());
    expect(Object.keys(itemBody(itemForm(item, "1.00"), 100)).toSorted()).toEqual(ITEM_IN.toSorted());
    expect(Object.keys(facilityBody(facilityForm(facility))).toSorted()).toEqual(FACILITY_IN.toSorted());
  });
  it("shows no last day for a booking of one day and sends none", () => {
    expect(bookingForm(booking).last_day).toBe("");
    expect(bookingBody(bookingForm(booking)).last_day).toBeNull();
    expect(bookingBody({ ...bookingForm(booking), id: null }).id).toBeUndefined();
  });
  it("keeps every opening window, midnight and closed weekdays", () => {
    const form = facilityForm(facility);
    expect(form.open[0]).toEqual([{ from: "08:00", to: "12:00" }, { from: "14:00", to: "00:00" }]);
    expect(facilityBody(form).hours).toEqual({ ...facility.hours, "2": [], "3": [], "4": [], "5": [], "6": [] });
    expect(facilityBody({ ...form, always: true, capacity: "" })).toMatchObject({ hours: {}, capacity: null });
  });
  it("sends a coach's last day only with a repetition", () => {
    const form = { title: "x", kind: "training", group_id: 1, first_day: "2027-01-05", last_day: "2027-02-02", start_time: "17:00", end_time: "18:00", repeat: "weekly", note: "" };
    expect(requestBody(form, 1).last_day).toBe("2027-02-02");
    expect(requestBody({ ...form, repeat: "none" }, 1).last_day).toBeNull();
  });
});

describe("the halls' amounts, days and conflicts", () => {
  it("tells an amount left out from text that is no amount", () => {
    expect(readAmount("  ")).toEqual({ value: null, wrong: false });
    expect(readAmount("12,50")).toEqual({ value: 1250, wrong: false });
    expect(readAmount("abc")).toEqual({ value: null, wrong: true });
    expect(readAmount("20,0,0").wrong).toBe(true);
  });
  it("shows every day a booking covers", () => {
    expect(bookingDays(booking, day, t)).toBe("2027-01-05");
    expect(bookingDays({ ...booking, last_day: "2027-01-07" }, day, t)).toBe("2027-01-05 – 2027-01-07");
    expect(bookingDays({ ...booking, repeat: "weekly" }, day, t)).toContain("weeklyUntil");
  });
  it("counts two slots that meet as one conflict", () => {
    expect(conflictCount([slot("a", ["b"]), slot("b", ["a"]), slot("c", [])])).toBe(1);
    expect(conflictCount([slot("a", ["b", "closed"]), slot("b", ["a"]), slot("r", ["a"], false)])).toBe(2);
  });
});
