/** "Good morning" / "Good afternoon" / "Good evening" for the given time. */
export function greeting(now: Date): string {
  const hour = now.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

/** "Friday, 19 December": the dashboard's date label. */
export function longDate(now: Date): string {
  return now.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
}
