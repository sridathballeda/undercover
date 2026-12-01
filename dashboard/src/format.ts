import type { DecisionKind, Status, TodoStatus } from "./types";

const dollars = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});

const day = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeZone: "UTC",
});

const moment = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeStyle: "short",
});

export const STATUSES: Status[] = [
  "waiting",
  "in_progress",
  "waiting_for_sign_off",
  "decided",
  "left_for_handler",
];

export const STATUS_LABELS: Record<Status, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  waiting_for_sign_off: "Waiting for sign-off",
  decided: "Decided",
  left_for_handler: "Left for a handler",
};

export const TODO_LABELS: Record<TodoStatus, string> = {
  to_do: "To do",
  in_progress: "In progress",
  done: "Done",
  left_for_handler: "Left for a handler",
};

export const DECISION_LABELS: Record<DecisionKind, string> = {
  approve: "Approved",
  decline: "Declined",
  refer: "Referred",
};

const ADD_ONS: Record<string, string> = {
  adventure_sports: "Adventure Sports",
  pre_existing_waiver: "Pre-Existing Condition Waiver",
  electronics_plus: "Electronics Plus",
};

/** Format US dollars, such as $1,250.00. */
export function money(amount: number): string {
  return dollars.format(amount);
}

/** Format a date such as 2026-06-24 as Jun 24, 2026. */
export function date(isoDate: string): string {
  return day.format(new Date(isoDate));
}

/** Format a time such as 2026-06-24T10:30:00+00:00 in the viewer's time zone. */
export function dateTime(isoTime: string): string {
  return moment.format(new Date(isoTime));
}

/** Turn a code such as trip_delay into Trip delay. */
export function sentence(code: string): string {
  const words = code.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function addOn(code: string): string {
  return ADD_ONS[code] ?? sentence(code);
}

const clockFormat = new Intl.DateTimeFormat("en-US", { timeStyle: "medium" });

/** Format the time of day of a timestamp, such as 4:00:29 PM. */
export function clock(isoTime: string): string {
  return clockFormat.format(new Date(isoTime));
}
